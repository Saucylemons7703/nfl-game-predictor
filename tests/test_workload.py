"""Real BUF stat snapshots with explicitly hypothetical lineup/coverage changes.

No scores, player statistics or sportsbook lines are invented. Removed rows
simulate missing historical involvement; they do not assert a real past injury.
"""

from datetime import datetime, timedelta, timezone
import json

import pytest

import data
import odds
import player_model
import prop_ui
from conftest import FIXTURES, NOW


def inputs(feeds, games, name):
    person = player_model.find_player(name, feeds['rosters']['rows'], ('BUF',), 2026)
    completed = data.completed_games(games, NOW)
    sample_ids = {g['game_id'] for g in completed if 'BUF' in (g['home_team'], g['away_team'])}
    sample_ids = set(sorted(sample_ids)[-5:])
    return person, completed, sample_ids


def adjustment(feeds, person, sample_ids, unavailable, field='receiving_yards', weekly=None):
    return player_model.workload_adjustment(person, field,
        feeds['weekly_players']['rows'] if weekly is None else weekly,
        sample_ids, feeds['rosters']['rows'], unavailable)


def player_id(feeds, name):
    return player_model.find_player(name, feeds['rosters']['rows'], ('BUF',), 2026)['gsis_id']


def test_receiver_boost_and_multiple_absences_do_not_stack(feeds, games):
    person, _, sample_ids = inputs(feeds, games, 'Dawson Knox')
    missing = {player_id(feeds, 'DJ Moore')}
    factor, note = adjustment(feeds, person, sample_ids, missing)
    assert factor == pytest.approx(1.10)
    assert 'DJ Moore out' in note and '5/5' in note
    missing.add(player_id(feeds, 'Khalil Shakir'))
    factor, _ = adjustment(feeds, person, sample_ids, missing, 'receptions')
    assert factor == pytest.approx(1.10)


def test_partial_or_already_reflected_absence_is_not_counted_twice(feeds, games):
    person, _, sample_ids = inputs(feeds, games, 'Khalil Shakir')
    missing = player_id(feeds, 'DJ Moore')
    excluded_game = sorted(sample_ids)[0]
    partial = [r for r in feeds['weekly_players']['rows']
               if not (r['player_id'] == missing and r['game_id'] == excluded_game)]
    factor, note = adjustment(feeds, person, sample_ids, {missing}, weekly=partial)
    assert factor == pytest.approx(1.08)
    assert '4/5' in note
    absent = [r for r in partial if not (r['player_id'] == missing and r['game_id'] in sample_ids)]
    assert adjustment(feeds, person, sample_ids, {missing}, weekly=absent) == (1.0, '')


def test_only_next_available_rb_gets_carry_boost(feeds, games):
    person, _, sample_ids = inputs(feeds, games, 'Ray Davis')
    missing = {player_id(feeds, 'James Cook')}
    factor, note = adjustment(feeds, person, sample_ids, missing, 'carries')
    assert factor == pytest.approx(1.25)
    assert 'James Cook out' in note and '5/5' in note
    other, _, _ = inputs(feeds, games, 'Ty Johnson')
    assert adjustment(feeds, other, sample_ids, missing, 'rushing_yards') == (1.0, '')
    missing.add(person['gsis_id'])
    factor, _ = adjustment(feeds, other, sample_ids, missing, 'rushing_yards')
    assert factor == pytest.approx(1.25)


def test_absent_or_unverified_players_and_unrelated_markets_are_not_boosted(feeds, games):
    person, _, sample_ids = inputs(feeds, games, 'Khalil Shakir')
    assert adjustment(feeds, person, sample_ids, {person['gsis_id']}) == (1.0, '')
    defender = player_id(feeds, 'Terrel Bernard')
    assert adjustment(feeds, person, sample_ids, {defender}) == (1.0, '')
    missing = {player_id(feeds, 'DJ Moore')}
    assert adjustment(feeds, person, sample_ids, missing, 'passing_tds') == (1.0, '')
    assert player_model.workload_adjustment(person, 'receiving_yards',
        feeds['weekly_players']['rows'], sample_ids, [], missing) == (1.0, '')
    # Old/future game rows outside the projection's baseline cannot change roles.
    only_baseline = [r for r in feeds['weekly_players']['rows'] if r['game_id'] in sample_ids]
    assert adjustment(feeds, person, sample_ids, missing) == adjustment(
        feeds, person, sample_ids, missing, weekly=only_baseline)


def test_workload_cap_survives_changes_to_editable_constants(monkeypatch, feeds, games):
    person, _, sample_ids = inputs(feeds, games, 'Khalil Shakir')
    monkeypatch.setattr(player_model, 'RECEIVING_WORKLOAD_BOOST', 0.50)
    factor, _ = adjustment(feeds, person, sample_ids, {player_id(feeds, 'DJ Moore')})
    assert factor == pytest.approx(1.25)


@pytest.mark.parametrize('name,field,kind,missing_name,boost', [
    ('Khalil Shakir', 'receiving_yards', 'yards', 'DJ Moore', 1.10),
    ('Khalil Shakir', 'receptions', 'count', 'DJ Moore', 1.10),
    ('Ray Davis', 'rushing_yards', 'yards', 'James Cook', 1.25),
    ('Ray Davis', 'carries', 'count', 'James Cook', 1.25),
])
def test_projection_updates_yards_or_counts_and_keeps_qb_safeguard(feeds, games, name, field, kind, missing_name, boost):
    person, completed, _ = inputs(feeds, games, name)
    args = (person, field, kind, feeds['weekly_players']['rows'],
            completed, feeds['stats']['rows'], 'KC', {'indoor': True})
    rosters = feeds['rosters']['rows']
    before = player_model.projection(*args, set(), rosters)
    after = player_model.projection(*args, {player_id(feeds, missing_name)}, rosters)
    assert not before['error'] and not after['error']
    assert after['expected'] == pytest.approx(before['expected'] * boost)
    if kind == 'yards':
        assert after['spread'] == pytest.approx(before['spread'] * boost)
    else:
        assert after['spread'] is None
    assert after['workload_factor'] == pytest.approx(boost)
    assert after['weather_factor'] == before['weather_factor']
    assert after['defense_factor'] == before['defense_factor']
    result = player_model.projection(*args, {player_id(feeds, 'Josh Allen')}, rosters)
    assert 'quarterback' in result['error']


def test_workload_note_is_visible_only_for_fresh_pregame_analysis(monkeypatch):
    event = json.loads((FIXTURES / 'odds_documentation.json').read_text())
    quote, = odds.quotes_from_event(event, 'player_pass_tds', 'draftkings')
    game = {'away_team': 'ARI', 'home_team': 'ATL',
            'kickoff': datetime.fromisoformat(event['commence_time'].replace('Z', '+00:00'))}
    projection = {'expected': quote['line'], 'kind': 'count', 'error': None,
                  'workload_factor': 1.10, 'workload_note': 'Test-only workload metadata'}
    clock = [datetime.fromisoformat(quote['updated_at'].replace('Z', '+00:00')) + timedelta(minutes=1)]
    monkeypatch.setattr(data, 'now_utc', lambda: clock[0])
    fetched_at = clock[0].isoformat()
    html = prop_ui.card_html(quote, None, projection, game, fetched_at, timezone.utc, 'Passing TDs')
    assert 'Workload +10% · assumed' in html
    assert projection['workload_note'] in html
    clock[0] += timedelta(minutes=31)
    html = prop_ui.card_html(quote, None, projection, game, fetched_at, timezone.utc, 'Passing TDs')
    assert 'NO LEAN' in html
    assert 'workload-note' not in html
    clock[0] = game['kickoff']
    html = prop_ui.card_html(quote, None, projection, game, clock[0].isoformat(), timezone.utc, 'Passing TDs')
    assert 'NO LEAN' in html
    assert 'workload-note' not in html
