"""Real snap/roster snapshots with hypothetical future availability overrides."""

import pandas as pd
import pytest

import data
import defense_roles
import player_model
from conftest import FIXTURES, NOW


@pytest.fixture
def context(games):
    rosters = pd.read_csv(FIXTURES / 'defensive_rosters.csv').to_dict('records')
    snaps = pd.read_csv(FIXTURES / 'defensive_snaps.csv').to_dict('records')
    completed = data.completed_games(games, NOW)
    kc = [g for g in completed if 'KC' in (g['home_team'], g['away_team'])][-5:]
    return rosters, snaps, completed, kc


def gsis(rosters, name):
    return next(p['gsis_id'] for p in rosters if p['full_name'] == name)


def test_regular_corner_and_interior_line_roles_are_inferred(context):
    rosters, snaps, _, games = context
    corner = defense_roles.adjustment('receiving_yards', 'KC', games, rosters,
        {gsis(rosters, 'Mansoor Delane')}, snaps)
    assert corner['factor'] == pytest.approx(1.05)
    assert 'inferred regular CB' in corner['note'] and '5/5' in corner['note']
    line = defense_roles.adjustment('rushing_yards', 'KC', games, rosters,
        {gsis(rosters, 'Chris Jones')}, snaps)
    assert line['factor'] == pytest.approx(1.05)
    assert 'interior lineman' in line['note']


def test_partial_participation_scales_boost_and_multiple_outs_do_not_stack(context):
    rosters, snaps, _, games = context
    missing = {gsis(rosters, 'Christian Roland-Wallace')}
    result = defense_roles.adjustment('receiving_yards', 'KC', games, rosters, missing, snaps)
    assert result['factor'] == pytest.approx(1.04)
    assert '4/5' in result['note']
    missing.add(gsis(rosters, 'Mansoor Delane'))
    assert defense_roles.adjustment('receiving_yards', 'KC', games, rosters, missing, snaps)['factor'] == pytest.approx(1.05)


def test_reserve_wrong_position_and_other_team_do_not_trigger_boost(context):
    rosters, snaps, _, games = context
    for name, field in [('Kristian Fulton', 'receiving_yards'),
                        ('Chris Jones', 'receiving_yards'),
                        ('Mansoor Delane', 'rushing_yards'),
                        ('Davison Igbinosun', 'receiving_yards')]:
        result = defense_roles.adjustment(field, 'KC', games, rosters, {gsis(rosters, name)}, snaps)
        assert result['factor'] == 1.0
        assert not result['note']
    result = defense_roles.adjustment('receptions', 'KC', games, rosters,
        {gsis(rosters, 'Mansoor Delane')}, snaps)
    assert result['factor'] == 1.0


def test_missing_identity_or_game_coverage_is_not_guessed(context):
    rosters, snaps, _, games = context
    missing = {gsis(rosters, 'Mansoor Delane')}
    assert defense_roles.adjustment('receiving_yards', 'KC', games, [], missing, snaps)['factor'] == 1.0
    partial = [r for r in snaps if r['game_id'] != games[-1]['game_id']]
    result = defense_roles.adjustment('receiving_yards', 'KC', games, rosters, missing, partial)
    assert result['factor'] == 1.0
    assert 'incomplete' in result['status']
    no_ids = [{**p, 'pfr_id': None} for p in rosters]
    assert defense_roles.adjustment('receiving_yards', 'KC', games, no_ids, missing, snaps)['factor'] == 1.0


def test_already_missing_defender_and_future_rows_do_not_change_baseline(context):
    rosters, snaps, _, games = context
    missing = {gsis(rosters, 'Mansoor Delane')}
    pfr = next(p['pfr_id'] for p in rosters if p['gsis_id'] in missing)
    without_player = [r for r in snaps if r['pfr_player_id'] != pfr]
    assert defense_roles.adjustment('receiving_yards', 'KC', games, rosters, missing, without_player)['factor'] == 1.0
    # Rows outside the given pregame opponent window are ignored.
    only_baseline = [r for r in snaps if r['game_id'] in {g['game_id'] for g in games}]
    assert defense_roles.adjustment('receiving_yards', 'KC', games, rosters, missing, snaps) == defense_roles.adjustment(
        'receiving_yards', 'KC', games, rosters, missing, only_baseline)


def test_projection_applies_defensive_boost_and_scales_uncertainty(feeds, context):
    rosters, snaps, completed, _ = context
    rosters += feeds['rosters']['rows']
    person = player_model.find_player('Khalil Shakir', feeds['rosters']['rows'], ('BUF',), 2026)
    args = (person, 'receiving_yards', 'yards', feeds['weekly_players']['rows'],
            completed, feeds['stats']['rows'], 'KC', {'indoor': True})
    before = player_model.projection(*args, set(), rosters, snaps)
    after = player_model.projection(*args, {gsis(rosters, 'Mansoor Delane')}, rosters, snaps)
    assert not after['error']
    assert after['expected'] == pytest.approx(before['expected'] * 1.05)
    assert after['spread'] == pytest.approx(before['spread'] * 1.05)
    assert after['defense_factor'] == before['defense_factor']
    assert after['workload_factor'] == before['workload_factor']
