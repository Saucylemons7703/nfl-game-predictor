"""Default-only recording, durable file round trips and honest grading cutoffs."""

from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path

import pytest

import data
import forecast
import model
import odds
import prediction_archive as archive
import schedule
from conftest import NOW


def save(case, folder):
    return archive.record(folder, case['version'], case['sources'], lambda: case['clock'][0])


def load(folder):
    return json.loads((folder / 'predictions' / '2026.json').read_text())


def test_round_trip_default_inputs_match_shared_scoring_and_use_no_odds(tmp_path, archive_case, monkeypatch):
    case = archive_case()
    monkeypatch.setattr(odds, 'request', lambda *a, **k: pytest.fail('Default recorder used the Odds API'))
    assert save(case, tmp_path) == 1
    document = archive.validate(load(tmp_path), 2026)
    record = document['predictions'][case['final']['game_id']]
    assert archive.utc(record['saved_at']) < case['final']['kickoff']
    assert record['kind'] == 'default' and record['model_version'] == case['version']
    assert record['inputs']['window'] == 0 and record['inputs']['impacts'] == [0.0] * 4
    inputs = record['inputs']
    expected = forecast.calculate(inputs['profiles'], inputs, record['prediction']['margin_sd'])
    assert record['prediction'] == expected
    assert record['sources']['games']['fetched_at'] == case['clock'][0].isoformat()
    # An identical/older timestamp is not a newer official prediction.
    before = (tmp_path / 'predictions' / '2026.json').read_bytes()
    assert save(case, tmp_path) == 0
    assert (tmp_path / 'predictions' / '2026.json').read_bytes() == before


def test_locked_record_survives_later_model_versions_and_processes(tmp_path, archive_case):
    case = archive_case()
    save(case, tmp_path)
    before = (tmp_path / 'predictions' / '2026.json').read_bytes()
    case['clock'][0] = case['final']['kickoff']
    case['version'] = 'a' * 40  # Test-only revision identity, never a football value.
    assert save(case, tmp_path) == 0
    assert (tmp_path / 'predictions' / '2026.json').read_bytes() == before


def test_real_past_finals_cannot_be_backfilled(tmp_path, feeds, monkeypatch):
    monkeypatch.setattr(data, 'now_utc', lambda: NOW)
    sources = deepcopy(feeds)
    sources['games']['rows'] = [g for g in sources['games']['rows'] if data.text(g['home_score'])]
    assert archive.record(tmp_path, 'a' * 40, sources, lambda: NOW) == 0
    assert not (tmp_path / 'predictions').exists()


@pytest.mark.parametrize('state', ['live', 'in_progress', 'postponed', 'cancelled'])
def test_ineligible_states_and_tba_never_record(tmp_path, archive_case, state):
    case = archive_case()
    row = next(r for r in case['sources']['games']['rows'] if r['game_id'] == case['final']['game_id'])
    row['status'] = state
    assert save(case, tmp_path) == 0
    row.pop('status')
    row['gametime'] = None
    assert save(case, tmp_path) == 0


def test_slow_calculation_cannot_cross_kickoff(tmp_path, archive_case, monkeypatch):
    case = archive_case()
    original = forecast.default_config
    def delayed(*args):
        config = original(*args)
        case['clock'][0] = case['final']['kickoff']
        return config
    monkeypatch.setattr(forecast, 'default_config', delayed)
    assert save(case, tmp_path) == 0
    assert not (tmp_path / 'predictions').exists()


def test_slow_write_leaves_previous_record_intact(tmp_path, archive_case, monkeypatch):
    case = archive_case()
    save(case, tmp_path)
    path = tmp_path / 'predictions' / '2026.json'
    before = path.read_bytes()
    case['clock'][0] += timedelta(minutes=30)
    original = Path.write_text
    def delayed(path, content, *args, **kwargs):
        written = original(path, content, *args, **kwargs)
        if path.suffix == '.tmp':
            case['clock'][0] = case['final']['kickoff']
        return written
    monkeypatch.setattr(Path, 'write_text', delayed)
    assert save(case, tmp_path) == 0
    assert path.read_bytes() == before
    assert not list(path.parent.glob('*.tmp'))


def test_reschedule_cannot_unlock_original_and_is_excluded(tmp_path, archive_case):
    case = archive_case()
    save(case, tmp_path)
    old = load(tmp_path)['predictions'][case['final']['game_id']]
    moved = {**case['final'], 'kickoff': case['final']['kickoff'] + timedelta(days=2),
             'away_score': None, 'home_score': None}
    now = case['final']['kickoff'] + timedelta(hours=1)
    assert not archive.eligible(moved, old, now)
    row, = archive.compare([moved], {moved['game_id']: old}, now)
    assert row['status'] == 'Schedule changed · excluded'
    assert archive.summary([row])['recorded_finals'] == 0


def test_recorded_prediction_compares_to_real_final_without_recalculating(tmp_path, archive_case):
    case = archive_case()
    save(case, tmp_path)
    record = load(tmp_path)['predictions'][case['final']['game_id']]
    row, = archive.compare([case['final']], {case['final']['game_id']: record}, NOW)
    predicted = record['prediction']
    actual = case['final']
    assert row['score_error'] == pytest.approx((abs(predicted['first_score'] - actual['away_score']) + abs(predicted['second_score'] - actual['home_score'])) / 2)
    assert row['total_error'] == pytest.approx(abs(predicted['first_score'] + predicted['second_score'] - actual['away_score'] - actual['home_score']))
    assert row['correct'] == ((predicted['first_probability'] > .5) == (actual['away_score'] > actual['home_score']))
    assert archive.summary([row])['recorded_finals'] == 1
    missing, = archive.compare([actual], {}, NOW)
    assert missing['status'] == 'Not recorded'
    assert archive.summary([missing])['accuracy'] is None


def test_real_overtime_tie_counts_for_score_errors_but_not_winner_accuracy(tmp_path, archive_case):
    case = archive_case('2026_05_NYG_WAS')
    save(case, tmp_path)
    records = load(tmp_path)['predictions']
    row, = archive.compare([case['final']], records, NOW)
    summary = archive.summary([row])
    assert 'Tie' in row['status']
    assert summary['recorded_finals'] == 1
    assert summary['decisions'] == 0 and summary['accuracy'] is None
    assert summary['score_mae'] is not None


def test_explicit_live_scores_are_not_final_or_training_history(games):
    final = next(g for g in games if g['game_id'] == '2026_15_SF_LAC')
    live = {**final, 'status': 'live'}
    assert schedule.game_state(live, NOW) == 'Live'
    assert data.completed_games([live], NOW) == []
    row, = archive.compare([live], {}, NOW)
    assert archive.summary([row])['finals'] == 0


@pytest.mark.parametrize('change', ['late', 'scenario', 'not_finite', 'identity', 'missing_inputs'])
def test_bad_archive_is_rejected_and_never_overwritten(tmp_path, archive_case, change):
    case = archive_case()
    save(case, tmp_path)
    document = load(tmp_path)
    record = document['predictions'][case['final']['game_id']]
    if change == 'late': record['saved_at'] = record['game']['kickoff']
    if change == 'scenario': record['inputs']['scenario'] = True
    if change == 'not_finite': record['prediction']['first_score'] = float('nan')
    if change == 'identity': record['game']['home_team'] = 'BUF'
    if change == 'missing_inputs': del record['inputs']['weather_label']
    path = tmp_path / 'predictions' / '2026.json'
    path.write_text(json.dumps(document))
    before = path.read_bytes()
    with pytest.raises(ValueError):
        save(case, tmp_path)
    assert path.read_bytes() == before


def test_missing_archive_is_empty_but_network_failure_is_not_missing(monkeypatch):
    class Missing:
        status_code = 404
    monkeypatch.setattr(archive.requests, 'get', lambda *a, **k: Missing())
    result = archive.read_public(2026)
    assert not result['error'] and not result['found']
    assert result['document']['predictions'] == {}
    def fail(*args, **kwargs):
        raise archive.requests.ConnectionError('Simulated transport outage')
    monkeypatch.setattr(archive.requests, 'get', fail)
    assert archive.read_public(2026)['error']


def test_default_neutral_home_and_weather_options_match_existing_model(feeds, games):
    neutral = next(g for g in games if g.get('location') == 'Neutral')
    config = forecast.default_config(neutral, games, feeds)
    assert config['home_side'] == 'neutral'
    assert config['window'] == 0 and config['impacts'] == [0.0] * 4
    assert config['scenario'] is False
