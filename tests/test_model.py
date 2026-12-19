from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

import data
import model


def game(week=1, home="BUF", away="KC", hs=30, aws=20, season=2026, kind="REG"):
    return {
        "game_id": f"{season}_{week:02}_{away}_{home}", "week": week,
        "season": season, "game_type": kind, "home_team": home, "away_team": away,
        "home_score": hs, "away_score": aws, "location": "Home",
        "gameday": f"2026-10-{week:02}", "gametime": "13:00",
    }


def test_current_season_and_daylight_saving():
    assert data.current_season(datetime(2027, 1, 25, tzinfo=timezone.utc)) == 2026
    assert data.current_season(datetime(2027, 9, 1, tzinfo=timezone.utc)) == 2027
    winter = data.kickoff({"gameday": "2026-01-10", "gametime": "13:00"})
    summer = data.kickoff({"gameday": "2026-09-10", "gametime": "13:00"})
    assert winter.astimezone(timezone.utc).hour == 18
    assert summer.astimezone(timezone.utc).hour == 17


def test_current_season_filter_and_future_scores_are_excluded():
    rows = [game(), game(season=2025), game(week=2, hs=None, aws=None), game(week=3)]
    games = data.season_games(rows, 2026)
    now = datetime(2026, 10, 2, 12, tzinfo=timezone.utc)
    assert len(games) == 3
    assert len(data.completed_games(games, now)) == 1
    assert len(data.upcoming_games(games, now)) == 1


def test_no_old_injury_report_is_substituted():
    report = [{"season": 2026, "team": "BUF", "week": 4, "gsis_id": "p1", "report_status": "Out"}]
    assert data.report_for_team(report, "BUF", 2026, 5) == {}
    assert "p1" in data.report_for_team(report, "BUF", 2026, 4)


def test_profile_uses_correct_home_away_scores_and_recent_window():
    games = [game(1), game(2, home="KC", away="BUF", hs=17, aws=24), game(3, hs=14, aws=14)]
    profile = model.team_profile(games, {}, "BUF", window=2)
    assert (profile["wins"], profile["losses"], profile["ties"]) == (2, 0, 1)
    assert profile["scored"] == 19
    assert profile["allowed"] == 15.5
    assert profile["passing"] is None
    assert model.team_profile(games, {}, "SF") is None


def test_opponent_stats_are_used_for_defense():
    g = game()
    stats = model.stats_index([
        {"game_id": g["game_id"], "team": "BUF", "passing_yards": 300, "rushing_yards": 120, "passing_interceptions": 1, "fumbles_lost_total": 0},
        {"game_id": g["game_id"], "team": "KC", "passing_yards": 200, "rushing_yards": 80, "passing_interceptions": 0, "fumbles_lost_total": 2},
    ])
    profile = model.team_profile([g], stats, "BUF")
    assert profile["passing_allowed"] == 200
    assert profile["turnovers"] == 1
    assert profile["takeaways"] == 2


def test_scenario_direction_and_indoor_weather():
    first = model.team_profile([game()], {}, "BUF")
    second = model.team_profile([game()], {}, "KC")
    neutral = model.predict(first, second, "neutral")
    home = model.predict(first, second, "first")
    offense_out = model.predict(first, second, "neutral", first_impact=4)
    defense_out = model.predict(first, second, "neutral", first_defense=3)
    assert home["first_probability"] > neutral["first_probability"]
    assert offense_out["first_probability"] < neutral["first_probability"]
    assert defense_out["second_score"] > neutral["second_score"]
    assert defense_out["first_score"] == neutral["first_score"]
    assert model.weather_effect({"indoor": True, "wind": 60, "temperature": -20, "precipitation": "Snow"}) == (1.0, 1.0)
    assert model.weather_effect({"wind": 30})[1] < 1


def test_simulations_are_reproducible_and_counted():
    first = model.team_profile([game()], {}, "BUF")
    second = model.team_profile([game()], {}, "KC")
    prediction = model.predict(first, second)
    one = model.simulate(prediction)
    assert sum(one.values()) == 10000
    assert one == model.simulate(prediction)
    assert 0 < prediction["first_probability"] < 1


def test_backtest_never_uses_the_game_it_is_predicting(monkeypatch):
    games = [game(week) for week in range(1, 6)]
    games[3]["home_score"] = 90
    predictions = []
    original = model.predict

    def track(*args, **kwargs):
        prediction = original(*args, **kwargs)
        predictions.append(prediction)
        return prediction

    monkeypatch.setattr(model, "predict", track)
    result = model.evaluate(games)
    assert result["games"] == 2
    # Week 4 is predicted from three 30-20 games, before the 90-point outcome.
    assert predictions[0]["first_score"] == 31
    assert predictions[0]["second_score"] == 19
    assert predictions[1]["first_score"] > 31


def test_defensive_absence_does_not_become_an_offensive_penalty():
    roster = [{"gsis_id": "defender", "position": "LB"}]
    offense, defense = model.suggested_lineup_impact(roster, ["defender"], [], "BUF")
    assert offense == 0
    assert defense > 0


def test_missing_forecast_cannot_be_treated_as_kickoff_weather(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"hourly": {"time": ["2026-12-01T12:00"], "temperature_2m": [None],
                               "wind_speed_10m": [5], "precipitation": [0], "snowfall": [0]}}

    monkeypatch.setattr(data.requests, "get", lambda *args, **kwargs: Response())
    with pytest.raises(ValueError, match="forecast window"):
        data.forecast_for_game({"lat": 40, "lon": -75}, datetime(2026, 12, 25, tzinfo=timezone.utc))
    with pytest.raises(ValueError, match="missing"):
        data.forecast_for_game({"lat": 40, "lon": -75}, datetime(2026, 12, 1, 12, tzinfo=timezone.utc))
