from datetime import datetime, timezone

import pytest

import data
import model
from conftest import NOW


def test_current_season_and_daylight_saving():
    assert data.current_season(datetime(2027, 1, 25, tzinfo=timezone.utc)) == 2026
    assert data.current_season(datetime(2027, 9, 1, tzinfo=timezone.utc)) == 2027
    winter = data.kickoff({'gameday': '2026-01-10', 'gametime': '13:00'})
    summer = data.kickoff({'gameday': '2026-09-10', 'gametime': '13:00'})
    assert winter.hour == 18
    assert summer.hour == 17
    assert winter.tzinfo == timezone.utc


def test_current_season_filter_and_future_scores_are_excluded(feeds, games):
    assert not data.season_games(feeds['games']['rows'], 2025)
    assert len(games) == 272
    assert all(g['kickoff'] < NOW for g in data.completed_games(games, NOW))
    assert all(g['kickoff'] > NOW for g in data.upcoming_games(games, NOW))


def test_no_old_injury_report_is_substituted(feeds):
    report = feeds['injuries']['rows']
    assert data.report_for_team(report, 'BUF', 2026, 16) == {}
    assert data.report_for_team(report, 'BUF', 2026, 15)


def test_profile_uses_correct_home_away_scores_and_recent_window(games):
    completed = data.completed_games(games, NOW)
    own = [g for g in completed if 'BUF' in (g['home_team'], g['away_team'])]
    scores = [g['home_score'] if g['home_team'] == 'BUF' else g['away_score'] for g in own]
    allowed = [g['away_score'] if g['home_team'] == 'BUF' else g['home_score'] for g in own]
    profile = model.team_profile(completed, {}, 'BUF', window=2)
    assert profile['scored'] == sum(scores[-2:]) / 2
    assert profile['allowed'] == sum(allowed[-2:]) / 2
    assert sum(profile[k] for k in ('wins', 'losses', 'ties')) == len(own)
    assert profile['passing'] is None
    assert model.team_profile([], {}, 'BUF') is None


def test_opponent_stats_are_used_for_defense(games, feeds):
    game = next(g for g in games if g['week'] == 1 and 'BUF' in (g['home_team'], g['away_team']))
    stats = model.stats_index(feeds['stats']['rows'])
    opponent = game['away_team'] if game['home_team'] == 'BUF' else game['home_team']
    own, other = stats[(game['game_id'], 'BUF')], stats[(game['game_id'], opponent)]
    profile = model.team_profile([game], stats, 'BUF')
    assert profile['passing_allowed'] == other['passing_yards']
    assert profile['turnovers'] == own['passing_interceptions'] + own['fumbles_lost_total']


def profiles(games):
    history = data.completed_games(games, NOW)
    return [model.team_profile(history, {}, t) for t in ('BUF', 'KC')]


def test_scenario_direction_and_indoor_weather(games):
    first, second = profiles(games)
    neutral = model.predict(first, second, 'neutral')
    home = model.predict(first, second, 'first')
    offense_out = model.predict(first, second, 'neutral', first_impact=4)
    defense_out = model.predict(first, second, 'neutral', first_defense=3)
    assert home['first_probability'] > neutral['first_probability']
    assert offense_out['first_probability'] < neutral['first_probability']
    assert defense_out['second_score'] > neutral['second_score']
    assert defense_out['first_score'] == neutral['first_score']
    assert model.weather_effect({'indoor': True, 'wind': 60, 'temperature': -20, 'precipitation': 'Snow'}) == (1.0, 1.0)
    assert model.weather_effect({'wind': 30})[1] < 1


def test_simulations_are_reproducible_and_counted(games):
    first, second = profiles(games)
    prediction = model.predict(first, second)
    one = model.simulate(prediction)
    assert sum(one.values()) == 10000
    assert one == model.simulate(prediction)
    assert 0 < prediction['first_probability'] < 1


def test_backtest_uses_only_prior_weeks(monkeypatch, games):
    completed = data.completed_games(games, NOW)
    original = model.team_profile
    seen = []

    def track(history, stats, team, window=5):
        result = original(history, stats, team, window)
        seen.append((list(history), team, result))
        return result

    monkeypatch.setattr(model, 'team_profile', track)
    result = model.evaluate(completed)
    assert result['games'] > 100
    for history, team, profile in seen:
        assert profile == original(history, {}, team)
    targets = sorted(completed, key=lambda g: g['week'])
    for target, first, second in zip(targets, seen[::2], seen[1::2]):
        assert all(h['week'] < target['week'] for h in first[0])
        assert all(h['week'] < target['week'] for h in second[0])


def test_defensive_absence_does_not_become_an_offensive_penalty(feeds):
    defender = next(p for p in feeds['rosters']['rows'] if p['position'] == 'LB')
    offense, defense = model.suggested_lineup_impact([defender], [defender['gsis_id']], [], 'BUF')
    assert offense == 0
    assert defense > 0


def test_missing_forecast_cannot_be_treated_as_kickoff_weather(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {'hourly': {'time': ['2026-12-01T12:00'], 'temperature_2m': [None],
                               'wind_speed_10m': [5], 'precipitation': [0], 'snowfall': [0]}}

    monkeypatch.setattr(data.requests, 'get', lambda *args, **kwargs: Response())
    with pytest.raises(ValueError, match='forecast window'):
        data.forecast_for_game({'lat': 40, 'lon': -75}, datetime(2026, 12, 25, tzinfo=timezone.utc))
    with pytest.raises(ValueError, match='missing'):
        data.forecast_for_game({'lat': 40, 'lon': -75}, datetime(2026, 12, 1, 12, tzinfo=timezone.utc))
