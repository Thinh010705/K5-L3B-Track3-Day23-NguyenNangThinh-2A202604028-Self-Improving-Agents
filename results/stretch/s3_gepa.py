"""Optimize a dev-only proposer using DSPy GEPA, then use the lab gates.

DSPy calls and lab repair calls have separate ledgers and disjoint cost caps.
All generated candidates and measurements stay in a fresh workspace.
"""
from dataclasses import asdict
import argparse
from decimal import Decimal
import json
import os
from pathlib import Path
import sys
import urllib.request
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import remaining_bonus as bonus
from harness.contracts import canonical, read_json, read_jsonl, utc_now, write_json, write_jsonl

METRIC_BUDGET = 24
HARD_LIMIT = 60


def split_budget(value):
    total = Decimal(value)
    if not total.is_finite() or total <= 0:
        raise ValueError('LLM_MAX_USD must be positive and finite')
    return total / 3, total - total / 3


def history_charge(entry, input_price, output_price):
    """DSPy 3.5 cache restores cost metadata but clears billable usage."""
    usage = entry.get('usage') or {}
    if not usage:
        return 0, 0, Decimal(0), True
    pt = usage.get('prompt_tokens', usage.get('input_tokens', 0))
    ct = usage.get('completion_tokens', usage.get('output_tokens', 0))
    reported = entry.get('cost')
    cost = Decimal(str(reported)) if reported is not None else pt * input_price + ct * output_price
    return pt, ct, cost, False


def prices(model):
    with urllib.request.urlopen('https://openrouter.ai/api/v1/models', timeout=30) as response:
        catalog = json.load(response)
    row = next((row for row in catalog['data'] if row['id'] == model), None)
    if row is None:
        raise ValueError('Configured model is absent from the OpenRouter catalog')
    result = {key: str(row['pricing'][key]) for key in ('prompt', 'completion')}
    if any(not Decimal(v).is_finite() or Decimal(v) < 0 for v in result.values()):
        raise ValueError('Invalid model prices')
    return result


def check_credit(key):
    request = urllib.request.Request('https://openrouter.ai/api/v1/key',
                                     headers={'Authorization': 'Bearer ' + key})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)['data']
    remaining = data.get('limit_remaining')
    if remaining is not None and Decimal(str(remaining)) <= 0:
        raise ValueError('OpenRouter key has no remaining credit under its spending limit')
    return {k: data.get(k) for k in ('limit', 'limit_remaining', 'usage')}


def main(model_override=None, gate_mode='mock', archive_name='s3'):
    import dspy
    from harness.agent import run_task
    from harness.llm import LabLLM
    from starter.guard import check_candidate
    from tools.lock import val_index

    config = bonus.settings()
    if not config.get('OPENROUTER_API_KEY'):
        raise ValueError('S3 needs an OPENROUTER_API_KEY configured outside evidence')
    model = model_override or config['LLM_MODEL']
    config['LLM_MODEL'] = model
    dspy_cap, harness_cap = split_budget(config['LLM_MAX_USD'])
    credit = check_credit(config['OPENROUTER_API_KEY'])
    pricing = prices(model)
    if not archive_name.replace('_', '').isalnum() or not archive_name.isascii():
        raise ValueError('Archive name must contain only ASCII letters, digits and underscores')
    if (bonus.ROOT / 'results/stretch' / archive_name).exists():
        raise ValueError('Completed S3 evidence already exists; will not overwrite it')
    work = bonus.prepare('s3-gepa-' + uuid.uuid4().hex[:8])
    dspy.configure_cache(disk_cache_dir=str(work / '.cache/dspy'))
    os.environ.update({k: v for k, v in config.items() if k.startswith(('LLM_', 'OPENROUTER_'))})
    os.environ.update(LLM_MODE='live', LLM_MODEL_BACKUP=model, LLM_MAX_USD=str(harness_cap))
    write_json(work / 'results/prices.json', {'model': model, 'checked_at': utc_now(), **pricing})
    write_json(work / 'results/credit_before.json', credit)
    usage_path = work / 'results/s3_usage.jsonl'
    usage_path.touch()
    input_price, output_price = (Decimal(pricing[k]) for k in ('prompt', 'completion'))
    remote_error = []

    class BudgetLM(dspy.LM):
        def __call__(self, prompt=None, **kwargs):
            if remote_error:
                raise RuntimeError('Previous model request failed; stop without further API requests')
            spent = sum((Decimal(r['cost_usd']) for r in read_jsonl(usage_path)), Decimal(0))
            # A byte per input token is conservative; include full Request repr
            # and adapter options. Reserve output before every remote request.
            size = len(str(prompt).encode()) + len(str({k: v for k, v in kwargs.items()
                                                       if k not in ('api_key',)}).encode())
            reserve = max(size, 4096) * input_price + 4096 * output_price
            if spent + reserve > dspy_cap:
                raise RuntimeError('DSPy cost cap reached before next request')
            start = len(self.history)
            try:
                result = super().__call__(prompt, **kwargs)
            except Exception:
                remote_error.append(True)
                raise
            for entry in self.history[start:]:
                usage = entry.get('usage') or {}
                pt, ct, cost, cache_hit = history_charge(entry, input_price, output_price)
                reported = entry.get('cost')
                row = {'call_id': uuid.uuid4().hex, 'ts': utc_now(), 'mode': 'live',
                       'provider': 'openrouter.ai', 'model': model, 'prompt_tokens': pt,
                       'completion_tokens': ct, 'cost_usd': str(cost),
                       'cache_hit': cache_hit,
                       'cost_source': ('cache_zero' if cache_hit else 'dspy_history'
                                       if reported is not None else 'catalog_times_history_tokens'),
                       'outputs': entry.get('outputs'), 'usage': usage}
                with usage_path.open('a', encoding='utf-8') as stream:
                    stream.write(canonical(row) + '\n')
                spent += cost
            if spent > dspy_cap:
                raise RuntimeError('DSPy actual usage exceeds cost cap')
            return result

    lm = BudgetLM('openrouter/' + model, api_key=config['OPENROUTER_API_KEY'],
                  api_base='https://openrouter.ai/api/v1', model_type='chat',
                  temperature=0, max_tokens=2048, num_retries=2, cache=True,
                  timeout=35, reasoning={'enabled': False})
    dspy.configure(lm=lm, adapter=dspy.ChatAdapter(), num_threads=1)
    request = bonus.payload()
    write_json(work / 'results/dev_context.json', request)

    class Propose(dspy.Signature):
        """Propose one focused configuration change using only dev cards and baseline config.
        Return a JSON object with exactly: change_type, target_file, content,
        target_cluster, hypothesis, predicted_delta_pp, predicted_token_change_pct.
        change_type is edit_prompt, add_skill or add_memory. edit_prompt replaces
        all of system_prompt.md. add_skill creates skills/<name>.md. add_memory
        appends 1-5 JSONL objects to memory.jsonl. Predictions are finite numbers.
        Each added instruction must follow from dev evidence in the input.
        Prefer a short add_skill focused on one failure family.
        """
        dev_context: str = dspy.InputField()
        proposal_json: str = dspy.OutputField()

    repair = LabLLM(work)
    repair.params['reasoning'] = {'enabled': False}
    repair.client.prices = {model: (pricing['prompt'], pricing['completion'])}
    rows = []
    metrics = []
    memo = {}
    candidates = {}

    def metric(gold, pred, trace=None, pred_name=None, pred_trace=None):
        if len(metrics) >= HARD_LIMIT:
            raise RuntimeError('Hard limit of 60 metric invocations reached')
        key = (gold.task_id, pred.proposal_json)
        cached = key in memo
        if not cached:
            try:
                proposal = bonus.proposal_text(pred.proposal_json)
                identity = canonical(asdict(proposal))
                if identity not in candidates:
                    path = work / 'search' / f'candidate_{len(candidates):03d}'
                    bonus.make_candidate(proposal, work / 'versions/v0', path)
                    guard = check_candidate(work / 'versions/v0', path,
                                            read_json(work / 'MUTABLE.json'), val_index(work))
                    candidates[identity] = (path, guard)
                path, guard = candidates[identity]
                if not guard.ok:
                    value, feedback = 0.0, 'Configuration guard: ' + ', '.join(guard.reason_codes)
                else:
                    result = run_task(work / 'tasks/dev' / gold.task_id, path, 'search', repair,
                                      's3-dev-' + uuid.uuid4().hex,
                                      hidden=work / 'evaluator/hidden' / gold.task_id / 'test_hidden.py')
                    rows.append(result)
                    value = float(result['passed'])
                    feedback = result['reason'] + '; tags=' + ','.join(result['failed_tags'])
            except ValueError as error:
                value, feedback = 0.0, 'Invalid proposal: ' + str(error)
            memo[key] = (value, feedback)
        value, feedback = memo[key]
        metrics.append({'call': len(metrics) + 1, 'task_id': gold.task_id, 'split': 'dev',
                        'score': value, 'feedback': feedback, 'cached_metric': cached})
        write_jsonl(work / 'results/s3_metrics.jsonl', metrics)
        write_jsonl(work / 'results/s3_dev_traces.jsonl', rows)
        return dspy.Prediction(score=value, feedback=feedback)

    # These are both subsets of dev. The lab val split is never used for search.
    dev = sorted(p.name for p in (work / 'tasks/dev').iterdir() if p.is_dir())
    examples = [dspy.Example(dev_context=json.dumps(request, ensure_ascii=False),
                             task_id=task).with_inputs('dev_context') for task in dev]
    optimizer = dspy.GEPA(metric=metric, max_metric_calls=METRIC_BUDGET,
                          reflection_lm=lm, reflection_minibatch_size=2,
                          num_threads=1, use_merge=False, track_stats=True,
                          seed=2311, log_dir=str(work / 'gepa'))
    program = optimizer.compile(dspy.Predict(Propose), trainset=examples[6:], valset=examples[:6])
    if remote_error or not metrics:
        raise RuntimeError('GEPA produced no usable measurements; no candidate will be gated')
    output = program(dev_context=json.dumps(request, ensure_ascii=False))
    proposal = bonus.proposal_text(output.proposal_json)
    write_json(work / 'results/selected_proposal.json', asdict(proposal))
    write_json(work / 'results/optimized_instructions.json',
               {name: pred.signature.instructions for name, pred in program.named_predictors()})
    # The final candidate and its paired measurement use the same lab path as core.
    # Subprocesses share the remaining repair cap and workspace ledger.
    os.environ['LLM_MAX_USD'] = str(harness_cap)
    report = bonus.evaluate(work, proposal, gate_mode, pricing=pricing)
    saved = bonus.archive(work, archive_name)
    shutil = bonus.shutil
    shutil.copytree(work / 'search', saved / 'search')
    shutil.copytree(work / 'gepa', saved / 'gepa')
    summary = {'status': 'completed', 'optimizer_mode': 'live', 'gate_mode': gate_mode, 'model': model,
               'optimizer': {'dspy': '3.5.0', 'gepa': '0.1.4',
                             'max_metric_calls': METRIC_BUDGET, 'hard_limit': HARD_LIMIT,
                             'actual_metric_invocations': len(metrics),
                             'unique_dev_evaluations': len(rows),
                             'gepa_reported_metric_calls': program.detailed_results.total_metric_calls},
               'train_ids': dev[6:], 'search_validation_ids': dev[:6], 'search_split': 'dev',
               'budget_usd': {'total': config['LLM_MAX_USD'], 'dspy': str(dspy_cap),
                              'harness': str(harness_cap)},
               'pricing': pricing, 'diff': (work / 'candidates/v1.diff').read_text(encoding='utf-8'),
               'decision': report['decision'], 'gate_report': report,
               'evidence': 'results/stretch/' + archive_name, 'release': 'not requested'}
    write_json(saved / 'summary.json', summary)
    write_json(bonus.ROOT / 'results/s3_gepa.json', summary)
    shutil.copy2(usage_path, bonus.ROOT / 'results/s3_usage.jsonl')
    print(json.dumps({'decision': report['decision'], 'metric_calls': len(metrics)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', help='Explicit OpenRouter model override; never changes core config')
    parser.add_argument('--gate-mode', choices=['mock', 'live'], default='mock')
    parser.add_argument('--archive-name', default='s3', help='New evidence directory; never overwrite a completed run')
    args = parser.parse_args()
    main(args.model, args.gate_mode, args.archive_name)
