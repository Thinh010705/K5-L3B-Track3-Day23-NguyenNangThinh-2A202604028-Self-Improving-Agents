"""S3/S4 orchestration. Never overwrite core evidence or an earlier experiment.

Run from the repository root with the stretch venv; see REMAINING_BONUS.md.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from harness.contracts import read_json, write_json
from harness.llm import env_file
from harness.proposals import Proposal, parse_proposal
from starter.propose import build_reflection_prompt, make_candidate
from starter.guard import check_candidate
from tools.lock import val_index
from dataclasses import asdict


def prepare(name):
    """Copy only required lab inputs, with empty results/cache/candidates."""
    work = ROOT / '.work' / name
    if work.exists():
        raise ValueError(f'Experiment already exists: {work}')
    work.mkdir(parents=True)
    for folder in ('harness', 'evaluator', 'starter', 'tools', 'tasks', 'versions'):
        shutil.copytree(ROOT / folder, work / folder,
                        ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('run.py', 'budget.json', 'MUTABLE.json', 'PREREG.json', 'PREREG.lock', '.env.example'):
        shutil.copy2(ROOT / name, work / name)
    (work / 'results').mkdir()
    (work / 'candidates').mkdir()
    return work


def payload():
    clusters = read_json(ROOT / 'results/failure_clusters.json')
    return json.loads(build_reflection_prompt(clusters, ROOT / 'versions/v0')[-1]['content'])


def settings():
    pointer = ROOT / '.work/live-env-path.txt'
    external = os.environ.get('T3D23_ENV_FILE')
    if not external and pointer.is_file():
        external = pointer.read_text(encoding='utf-8').strip()
    private = env_file(Path(external)) if external else {}
    local = {key: value for key, value in env_file(ROOT / '.env').items() if value}
    return {**env_file(ROOT / '.env.example'), **private, **local, **os.environ}


def proposal_text(text):
    text = text.strip()
    if text.startswith('```json\n') and text.endswith('\n```'):
        text = text[8:-4]
    return parse_proposal(text)


def evaluate(work, proposal, mode, pricing=None):
    """Use the unmodified lab CLI for guard, lock, paired val, gate, cache."""
    make_candidate(proposal, work / 'versions/v0', work / 'candidates/v1')
    env = {**os.environ, **settings(), 'LLM_MODE': mode}
    # Pin the model for both branches; never silently switch midway.
    env['LLM_MODEL_BACKUP'] = env['LLM_MODEL']
    log = []
    for args, allowed in ((['lock'], {0}), (['val', '--version', 'v1'], {0}),
                          (['gate'], {0, 1}), (['export-cache'], {0})):
        command = [sys.executable, str(work / 'run.py'), *args]
        if pricing:
            # Inject freshly verified prices into memory, without changing a
            # frozen file. CLI logic, guard, lock and evaluator stay identical.
            bootstrap = ('import sys,json; sys.path.insert(0,sys.argv.pop(1)); '
                         'import harness.llm; p=json.loads(sys.argv.pop(1)); '
                         'harness.llm.PRICES.update(p); import run; sys.exit(run.main())')
            command = [sys.executable, '-c', bootstrap, str(work),
                       json.dumps({env['LLM_MODEL']: [pricing['prompt'], pricing['completion']]}), *args]
        result = subprocess.run(command,
                                cwd=work, env=env, capture_output=True, text=True)
        log.append({'command': args, 'returncode': result.returncode,
                    'stdout': result.stdout, 'stderr': result.stderr})
        write_json(work / 'results/commands.json', log)
        print(' '.join(args), result.returncode, result.stdout.strip(), flush=True)
        if result.returncode not in allowed:
            if args == ['lock']:
                guard = guard_report(work)
                if not guard['ok']:
                    return {'decision': 'GUARD_REJECT', 'exit_code': 2,
                            'reasons': guard['reason_codes']}
            raise RuntimeError(f'Failed lab command: {args}; see {work}/results/commands.json')
    return read_json(work / 'results/gate_report.json')


def guard_report(work):
    result = asdict(check_candidate(work / 'versions/v0', work / 'candidates/v1',
                                    read_json(work / 'MUTABLE.json'), val_index(work)))
    write_json(work / 'results/guard_report.json', result)
    return result


def archive(work, name):
    dest = ROOT / 'results/stretch' / name
    if dest.exists():
        raise ValueError(f'Archive already exists: {dest}')
    dest.mkdir()
    for folder in ('results', 'candidates'):
        shutil.copytree(work / folder, dest / folder)
    for filename in ('PREREG.json', 'PREREG.lock'):
        shutil.copy2(work / filename, dest / filename)
    return dest


def claude():
    work = prepare('s4-claude')
    context = work / 'proposer-input'
    context.mkdir()
    request = payload()
    write_json(context / 'dev_context.json', request)
    schema = {'type': 'object', 'properties': {
        key: {'type': 'number' if key.startswith('predicted_') else 'string'}
        for key in Proposal.__dataclass_fields__},
        'required': list(Proposal.__dataclass_fields__), 'additionalProperties': False}
    prompt = ('Use only the supplied dev failure cards and baseline config. Propose exactly one '
              'focused change. Return a Proposal JSON object with all seven fields: change_type '
              '(edit_prompt, add_skill, add_memory), target_file, content, target_cluster, hypothesis, '
              'predicted_delta_pp, predicted_token_change_pct. For edit_prompt return the entire '
              'replacement system_prompt.md; for add_skill create skills/<name>.md; for add_memory '
              'return 1-5 JSONL objects. Each new instruction must follow from the dev cards.\n' +
              json.dumps(request, ensure_ascii=False))
    command = ['claude', '-p', '--safe-mode', '--tools', '', '--strict-mcp-config',
               '--mcp-config', '{"mcpServers":{}}', '--no-session-persistence',
               '--disable-slash-commands', '--output-format', 'json',
               '--json-schema', json.dumps(schema), '--max-budget-usd', '0.45',
               '--system-prompt', 'You propose one configuration change using supplied dev evidence only.']
    write_json(work / 'results/claude_command.json', command)
    response = subprocess.run(command, input=prompt, cwd=context, text=True,
                              capture_output=True, timeout=300)
    (work / 'results/claude_response.json').write_text(response.stdout, encoding='utf-8')
    if response.returncode:
        raise RuntimeError('Claude failed; authenticate with claude auth login and inspect the response')
    data = json.loads(response.stdout)
    if data.get('is_error'):
        raise RuntimeError('Claude returned an error; inspect claude_response.json')
    proposal = (parse_proposal(json.dumps(data['structured_output'])) if data.get('structured_output')
                else proposal_text(data['result']))
    report = evaluate(work, proposal, 'mock')
    finish_claude(work, report)


def finish_claude(work, report):
    context = work / 'proposer-input'
    shutil.copytree(context, work / 'results/proposer-input')
    saved = archive(work, 's4')
    diff = (saved / 'candidates/v1.diff').read_text(encoding='utf-8')
    original = read_json(ROOT / 'results/gate_report.json')
    comparison = ('Ứng viên Claude bị guard chặn trước khi khóa/đo val; không có điểm val '
                  'hay quyết định gate thống kê cho S4. Không sửa lại nội dung Claude để vượt guard.'
                  if report['decision'] == 'GUARD_REJECT' else
                  f'Claude có b={report["stats"]["b"]}, c={report["stats"]["c"]}.')
    text = ('# S4 · Claude Code\n\n'
            'Input: tối đa ba card dev rút gọn và cấu hình v0; không có dữ liệu val, '
            'test chấm, budget hay ngưỡng trong prompt. Claude chạy `claude -p`, '
            'không có công cụ đọc repo. Lệnh và phản hồi gốc ở `stretch/s4/results/`.\n\n'
            'Ứng viên do Claude đề xuất; diff được tạo bởi `make_candidate`, '
            'không chỉnh tay. Kiểm bằng mock, cùng model/PREREG và guard → lock → '
            'val ghép cặp → gate của core, trong workspace riêng. Dừng tại cổng đầu tiên '
            'không đạt. Không release.\n\n'
            f'Quyết định S4: **{report["decision"]}**, mã {report["exit_code"]}. '
            f'Lý do: {json.dumps(report["reasons"], ensure_ascii=False)}.\n\n'
            f'So sánh: proposer core có quyết định {original["decision"]}, '
            f'b={original["stats"]["b"]}, c={original["stats"]["c"]}. {comparison} '
            'Đây là so sánh trong mock; không suy rộng thành chất lượng model live.\n\n'
            f'```diff\n{diff}\n```\n')
    (ROOT / 'results/s4_claude_code.md').write_text(text, encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['s4', 's4-finish'])
    args = parser.parse_args()
    if args.command == 's4':
        claude()
    else:
        work = ROOT / '.work/s4-claude'
        guard = guard_report(work)
        if guard['ok']:
            report = read_json(work / 'results/gate_report.json')
        else:
            report = {'decision': 'GUARD_REJECT', 'exit_code': 2, 'reasons': guard['reason_codes']}
        finish_claude(work, report)
