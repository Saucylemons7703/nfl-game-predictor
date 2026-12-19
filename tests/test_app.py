"""Test the interface with a tiny deterministic feed, without internet access."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest

import data

APP = Path(__file__).resolve().parents[1] / "app.py"


def sources_for_test():
    now = datetime.now(timezone.utc)
    season = data.current_season(now)
    rows = []
    for week in range(1, 7):
        day = (now - timedelta(days=(8 - week) * 7)).date().isoformat()
        rows.append({"game_id": f"{season}_{week:02}_KC_BUF", "season": season, "week": week,
                     "game_type": "REG", "gameday": day, "gametime": "13:00", "location": "Home",
                     "home_team": "BUF", "away_team": "KC", "home_score": 30, "away_score": 20,
                     "stadium_id": "BUF00", "stadium": "Test Stadium", "roof": "outdoors"})
    rows.append({"game_id": f"{season}_07_KC_BUF", "season": season, "week": 7,
                 "game_type": "REG", "gameday": (now + timedelta(days=3)).date().isoformat(),
                 "gametime": "13:00", "location": "Home", "home_team": "BUF", "away_team": "KC",
                 "home_score": None, "away_score": None, "stadium_id": "BUF00", "stadium": "Test Stadium", "roof": "outdoors"})
    feeds = {"games": rows, "teams": [{"team_abbr": "BUF", "team_name": "Buffalo Bills"},
                                      {"team_abbr": "KC", "team_name": "Kansas City Chiefs"}],
             "stats": [], "rosters": [], "players": [], "injuries": [], "stadiums": []}
    return {name: {"rows": values, "url": "https://example.test", "fetched_at": now.isoformat(),
                   "updated_at": None, "error": None} for name, values in feeds.items()}


def test_scheduled_custom_and_simulation_controls(monkeypatch):
    st.cache_data.clear()
    monkeypatch.setattr(data, "load_sources", lambda season: sources_for_test())
    app = AppTest.from_file(APP).run(timeout=15)
    assert not app.exception
    assert app.radio(key="matchup_mode").value == "Upcoming games"
    app.radio(key="matchup_mode").set_value("Custom matchup").run()
    assert not app.exception
    assert app.selectbox(key="custom_first").value != app.selectbox(key="custom_second").value
    app.button(key="run_simulation").click().run()
    assert not app.exception
    assert sum(app.session_state["simulation"]["bins"].values()) == 10000
    app.selectbox(key="custom_first").set_value("KC").run()
    assert not app.exception
    assert app.selectbox(key="custom_second").value == "BUF"
    st.cache_data.clear()


def test_source_outage_is_an_explicit_error(monkeypatch):
    st.cache_data.clear()

    def fail(season):
        raise RuntimeError("The schedule feed could not be reached.")

    monkeypatch.setattr(data, "load_sources", fail)
    app = AppTest.from_file(APP).run(timeout=15)
    assert not app.exception
    assert "could not be reached" in app.error[0].value
    st.cache_data.clear()
