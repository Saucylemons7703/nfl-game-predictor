from datetime import datetime, timedelta, timezone
import json
from math import exp
from pathlib import Path

import pytest
import streamlit as st

import data
import model
import odds
import player_model
import prop_ui
from conftest import NOW


def test_poisson_counts_and_whole_number_pushes():
    half = player_model.probabilities(1, None, 0.5, "count")
    whole = player_model.probabilities(1, None, 1, "count")
    assert half["Under"] == pytest.approx(exp(-1))
    assert half["Push"] == 0
    assert whole["Push"] == pytest.approx(exp(-1))
    assert sum(whole.values()) == pytest.approx(1)
    yards = player_model.probabilities(100, 20, 100, "yards")
    assert yards["Push"] > 0
    assert yards["Over"] == pytest.approx(yards["Under"])
    assert sum(yards.values()) == pytest.approx(1)


def test_real_player_identity_stats_and_availability(feeds, games):
    person = player_model.find_player("Josh Allen", feeds["rosters"]["rows"], ("BUF", "KC"), 2026)
    assert person and person["gsis_id"]
    completed = data.completed_games(games, NOW)
    args = [person, "passing_yards", "yards", feeds["weekly_players"]["rows"],
            completed, feeds["stats"]["rows"], "KC"]
    result = player_model.projection(*args, {"indoor": True}, set())
    assert not result["error"]
    assert result["sample"] == 5
    assert result["expected"] > 0
    comparison = player_model.compare(result, result["expected"])
    assert comparison["lean"] == "No clear edge"
    assert player_model.projection(*args, {}, {person["gsis_id"]})["error"]
    receiver = next(p for p in feeds["rosters"]["rows"] if p["position"] == "WR" and p["status"] == "ACT")
    changed_qb = args.copy()
    changed_qb[0] = receiver
    changed_qb[1] = "receiving_yards"
    assert "quarterback" in player_model.projection(*changed_qb, {}, {person["gsis_id"]})["error"]
    wet = player_model.projection(*args, {"wind": 40, "precipitation": "Rain"}, set())
    assert wet["expected"] < result["expected"]
    thin = args.copy()
    thin[3] = thin[3][:1]
    assert player_model.projection(*thin, {}, set())["error"]


def test_real_documentation_quote_preserves_book_line_and_time():
    # Official documentation example, not a live line or an application fallback.
    payload = json.loads((Path(__file__).with_name("fixtures") / "odds_documentation.json").read_text())
    quote, = odds.quotes_from_event(payload, "player_pass_tds", "draftkings")
    assert quote["event_id"] == payload["id"]
    assert quote["player"] == "David Blough"
    assert quote["line"] == 0.5
    assert quote["prices"] == {"Over": -205, "Under": 150}
    assert quote["updated_at"] == "2023-01-01T05:31:29Z"
    assert not odds.quotes_from_event(payload, "player_receptions", "draftkings")
    assert prop_ui.is_stale(quote, NOW.isoformat(), NOW)


def test_cache_reuses_a_requested_market(monkeypatch):
    st.cache_data.clear()
    calls = []

    def unavailable(path, params, api_key):
        calls.append((path, params))
        return {"error": "Provider unavailable"}

    monkeypatch.setattr(odds, "request", unavailable)
    for _ in range(2):
        prop_ui.get_lines("event-id", "player_pass_yds", "prizepicks", "test-only-non-secret")
    assert len(calls) == 1
    assert calls[0][1]["markets"] == "player_pass_yds"
    assert calls[0][1]["bookmakers"] == "prizepicks"
    st.cache_data.clear()


def test_rate_limit_respects_retry_after_and_hides_provider_text(monkeypatch):
    calls = []
    monkeypatch.setattr(odds, "_backoff_until", 0)
    monkeypatch.setattr(odds, "_quota", {})

    class Limited:
        status_code = 429
        headers = {"Retry-After": "120", "x-requests-remaining": "5", "x-requests-used": "495"}

    def limited(*args, **kwargs):
        calls.append(kwargs)
        return Limited()

    monkeypatch.setattr(odds.requests, "get", limited)
    first = odds.request("/events", {}, "test-only-non-secret")
    second = odds.request("/events", {}, "test-only-non-secret")
    assert first["error"] and second["error"]
    assert len(calls) == 1
    assert "apiKey" not in calls[0]["params"]
    assert calls[0]["headers"] == {"x-api-key": "test-only-non-secret"}
    assert odds.quota_snapshot()["remaining"] == 5
    assert odds._backoff_until > odds.time.monotonic() + 100


def test_total_uncertainty_comes_from_total_errors(games):
    evaluation = model.evaluate(data.completed_games(games, NOW))
    assert evaluation["total_samples"] >= evaluation["games"]
    assert evaluation["total_sd"] > 0
    assert model.evaluate([])["total_sd"] is None
