from copy import deepcopy
from datetime import timedelta
from zoneinfo import ZoneInfo

import data
import schedule
from conftest import NOW


def test_thursday_through_monday_stay_in_one_week(games):
    key = schedule.current_week(games, NOW)
    assert key == (2026, 'REG', 15)
    slate = [g for g in games if schedule.week_key(g) == key]
    assert len(slate) == 16
    assert schedule.game_state(slate[0], NOW) == 'Final'
    assert slate[-1]['gameday'] == '2026-12-21'


def test_rollover_requires_actual_results(games):
    monday = next(g for g in games if g['game_id'] == '2026_14_PIT_JAX')
    assert schedule.current_week(games, monday['kickoff'] + timedelta(hours=5)) == (2026, 'REG', 15)
    missing = deepcopy(games)
    pending = next(g for g in missing if g['game_id'] == monday['game_id'])
    pending['home_score'] = None
    assert schedule.current_week(missing, NOW) == (2026, 'REG', 14)
    pending['status'] = 'postponed'
    assert schedule.current_week(missing, NOW) == (2026, 'REG', 14)
    pending['status'] = 'cancelled'
    assert schedule.current_week(missing, NOW) == (2026, 'REG', 15)


def test_locks_at_exact_kickoff_and_tba_stays_unknown(games):
    game = next(g for g in games if g['game_id'] == '2026_15_CHI_BUF')
    start = game['kickoff']
    assert schedule.lock_reason(game, start - timedelta(microseconds=1)) is None
    assert schedule.lock_reason(game, start)
    assert schedule.lock_reason(game, start + timedelta(hours=1))
    unknown = game.copy()
    unknown['gametime'] = None
    unknown['kickoff'] = data.kickoff(unknown)
    assert unknown['kickoff'] is None
    assert schedule.lock_reason(unknown, NOW)
    assert data.season_games([unknown], 2026)[0]['kickoff'] is None


def test_new_year_and_viewer_timezones(games):
    game = next(g for g in games if g['game_id'] == '2026_18_DAL_WAS')
    assert game['kickoff'].year == 2027
    assert schedule.week_key(game)[0] == 2026
    assert data.current_season(game['kickoff']) == 2026
    assert game['kickoff'].astimezone(ZoneInfo('America/Los_Angeles')).hour == 10
    assert game['kickoff'].astimezone(ZoneInfo('Asia/Kolkata')).hour == 23
