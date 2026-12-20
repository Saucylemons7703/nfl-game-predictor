"""Run the workflow's actual branch commands against a disposable local remote."""

from datetime import timedelta
import json
import os
from pathlib import Path
import subprocess

import yaml

import prediction_archive as archive


WORKFLOW = Path(__file__).resolve().parents[1] / '.github/workflows/record-predictions.yml'


def command(args, cwd, env=None):
    return subprocess.run(args, cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


def test_workflow_only_schedules_default_branch_and_limits_writer_permissions():
    workflow = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
    assert set(workflow['on']) == {'schedule', 'workflow_dispatch'}
    assert workflow['permissions'] == {'contents': 'read'}
    job = workflow['jobs']['record']
    assert job['if'] == "github.ref == 'refs/heads/main'"
    assert job['permissions'] == {'contents': 'write'}
    assert workflow['concurrency']['cancel-in-progress'] == 'false'
    runs = '\n'.join(step.get('run', '') for step in job['steps'])
    assert 'git push origin HEAD:refs/heads/prediction-history' in runs
    assert '--force' not in runs and 'ODDS_API_KEY' not in runs


def test_first_and_later_runs_publish_history_without_changing_main(tmp_path, archive_case):
    workflow = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
    steps = {step['name']: step for step in workflow['jobs']['record']['steps'] if 'name' in step}
    remote, seed = tmp_path / 'remote.git', tmp_path / 'seed'
    seed.mkdir()
    command(['git', 'init', '--bare', str(remote)], tmp_path)
    command(['git', 'init', '-b', 'main'], seed)
    command(['git', 'config', 'user.name', 'Test'], seed)
    command(['git', 'config', 'user.email', 'test@local.invalid'], seed)
    (seed / 'app.py').write_text('# Source marker for a local Git protocol test.\n')
    command(['git', 'add', '.'], seed)
    command(['git', 'commit', '-m', 'Source baseline'], seed)
    source_head = command(['git', 'rev-parse', 'HEAD'], seed)
    command(['git', 'remote', 'add', 'origin', str(remote)], seed)
    command(['git', 'push', 'origin', 'main'], seed)
    app = tmp_path / 'app'
    command(['git', 'clone', '--branch', 'main', str(remote), str(app)], tmp_path)
    case = archive_case()
    for run in range(2):
        output = tmp_path / f'output-{run}'
        env = {**os.environ, 'GITHUB_OUTPUT': str(output), 'GITHUB_SHA': source_head}
        command(['bash', '-e', '-o', 'pipefail', '-c', steps['Find the history branch']['run']], app, env)
        fields = dict(line.split('=', 1) for line in output.read_text().splitlines())
        assert fields['exists'] == ('true' if run else 'false')
        history = tmp_path / f'history-{run}'
        command(['git', 'clone', '--branch', 'prediction-history' if run else 'main', str(remote), str(history)], tmp_path)
        if not run:
            command(['git', 'checkout', fields['ref']], history)
            command(['bash', '-e', '-o', 'pipefail', '-c', steps['Initialize the data-only branch when needed']['run']], history, env)
        archive.record(history, case['version'], case['sources'], lambda: case['clock'][0])
        command(['bash', '-e', '-o', 'pipefail', '-c', steps['Publish only the history branch']['run']], history, env)
        assert command(['git', '--git-dir', str(remote), 'rev-parse', 'refs/heads/main'], tmp_path) == source_head
        files = command(['git', '--git-dir', str(remote), 'ls-tree', '-r', '--name-only', 'prediction-history'], tmp_path)
        assert files == 'predictions/2026.json'
        saved = command(['git', '--git-dir', str(remote), 'show', 'prediction-history:predictions/2026.json'], tmp_path)
        assert json.loads(saved)['predictions'][case['final']['game_id']]['saved_at'] == case['clock'][0].isoformat()
        case['clock'][0] += timedelta(minutes=30)
