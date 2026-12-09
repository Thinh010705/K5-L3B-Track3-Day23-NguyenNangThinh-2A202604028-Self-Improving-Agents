"""Offline checks for isolation and dev-only proposer inputs."""
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import remaining_bonus as bonus


def test_new_nonempty_dotenv_overrides_previous_private_config(tmp_path, monkeypatch):
    (tmp_path / '.work').mkdir()
    private = tmp_path / 'private.env'
    private.write_text('OPENROUTER_API_KEY=previous-test-value\n')
    (tmp_path / '.work/live-env-path.txt').write_text(str(private))
    (tmp_path / '.env').write_text('OPENROUTER_API_KEY=new-test-value\n')
    monkeypatch.setattr(bonus, 'ROOT', tmp_path)
    monkeypatch.delenv('OPENROUTER_API_KEY', raising=False)
    monkeypatch.delenv('T3D23_ENV_FILE', raising=False)
    assert bonus.settings()['OPENROUTER_API_KEY'] == 'new-test-value'
    (tmp_path / '.env').write_text('OPENROUTER_API_KEY=\n')
    assert bonus.settings()['OPENROUTER_API_KEY'] == 'previous-test-value'


def test_proposer_input_contains_only_dev_cards_and_baseline():
    request = bonus.payload()
    assert set(request) == {'split', 'cards', 'config'}
    assert request['split'] == 'dev'
    assert 1 <= len(request['cards']) <= 3
    assert all(set(card) == {'key', 'count', 'events'} for card in request['cards'])
    assert 'PREREG' not in str(request)
    assert 'val-' not in str(request)


def test_prepare_has_empty_ledger_and_preserves_previous_workspace(tmp_path, monkeypatch):
    original = bonus.ROOT
    # Copy real lab inputs into a temporary source root, excluding all secrets.
    for name in ('harness', 'evaluator', 'starter', 'tools', 'tasks', 'versions'):
        bonus.shutil.copytree(original / name, tmp_path / name)
    for name in ('run.py', 'budget.json', 'MUTABLE.json', 'PREREG.json', 'PREREG.lock', '.env.example'):
        bonus.shutil.copy2(original / name, tmp_path / name)
    monkeypatch.setattr(bonus, 'ROOT', tmp_path)
    work = bonus.prepare('trial')
    assert not (work / '.env').exists()
    assert not (work / 'results/llm_usage.jsonl').exists()
    assert not (work / 'results/lock.json').exists()
    assert not list((work / 'candidates').iterdir())
    (work / 'keep').write_text('evidence')
    try:
        bonus.prepare('trial')
    except ValueError:
        pass
    else:
        raise AssertionError('An existing experiment must never be overwritten')
    assert (work / 'keep').read_text() == 'evidence'
    core_usage = (original / 'results/llm_usage.jsonl').read_bytes()
    record = bonus.read_json(original / 'results/candidate.json')
    proposal = bonus.parse_proposal(bonus.json.dumps({
        key: record[key] for key in bonus.Proposal.__dataclass_fields__}))
    report = bonus.evaluate(work, proposal, 'mock')
    assert report['decision'] == 'REJECT'
    assert report['stats']['n'] == 40
    assert report['stats']['b'] == report['stats']['c'] == 4
    assert (work / 'results/lock.json').is_file()
    assert list((work / 'results/llm_cache').glob('*.json'))
    assert (original / 'results/llm_usage.jsonl').read_bytes() == core_usage


def test_s3_metric_limit_and_separate_budget():
    spec = importlib.util.spec_from_file_location('s3_gepa', HERE / 's3_gepa.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert 0 < module.METRIC_BUDGET <= module.HARD_LIMIT == 60
    dspy_cap, harness_cap = module.split_budget('0.45')
    assert dspy_cap > 0 and harness_cap > 0
    assert dspy_cap + harness_cap == module.Decimal('0.45')
    price = module.Decimal('0.000001')
    assert module.history_charge({'usage': {}, 'cost': 0.05}, price, price) == (0, 0, 0, True)
    assert module.history_charge({'usage': {'prompt_tokens': 10, 'completion_tokens': 2},
                                  'cost': 0.000012}, price, price) == (10, 2, module.Decimal('0.000012'), False)
