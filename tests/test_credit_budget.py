"""Public hosting budget checks never call the real odds provider."""

from datetime import datetime, timezone

import pytest
import streamlit as st

import data
import odds
import prop_ui


def test_paid_calls_stop_at_owner_ceiling_without_http(monkeypatch):
    monkeypatch.setattr(odds, '_backoff_until', 0)
    monkeypatch.setattr(odds, '_quota', {'used': 400, 'remaining': 100, 'checked_at': data.now_utc().isoformat()})
    monkeypatch.setenv('ODDS_MONTHLY_CREDIT_LIMIT', '400')
    calls = []
    monkeypatch.setattr(odds.requests, 'get', lambda *a, **k: calls.append(a))
    result = odds.request('/events/test/odds', {}, 'test-only-non-secret')
    assert 'monthly' in result['error']
    assert not calls


def test_unknown_usage_fails_closed_and_owner_limit_is_server_config(monkeypatch):
    monkeypatch.setattr(odds, '_backoff_until', 0)
    monkeypatch.setattr(odds, '_quota', {})
    result = odds.request('/events/test/odds', {}, 'test-only-non-secret')
    assert 'could not be verified' in result['error']
    monkeypatch.setenv('ODDS_MONTHLY_CREDIT_LIMIT', '20')
    assert odds.monthly_credit_limit() == 20
    monkeypatch.setenv('ODDS_MONTHLY_CREDIT_LIMIT', 'invalid')
    assert odds.monthly_credit_limit() == 400


def test_free_event_discovery_can_observe_new_month_after_exhaustion(monkeypatch):
    monkeypatch.setattr(odds, '_backoff_until', 0)
    monkeypatch.setattr(odds, '_quota', {'used': 500, 'remaining': 0})
    class Response:
        status_code = 200
        headers = {'x-requests-used': '0', 'x-requests-remaining': '500', 'x-requests-last': '0'}
        def json(self):
            return []  # An explicitly empty event response, not fabricated games.
    calls = []
    monkeypatch.setattr(odds.requests, 'get', lambda *a, **k: calls.append(a) or Response())
    result = odds.request('/events', {}, 'test-only-non-secret')
    assert not result['error'] and len(calls) == 1
    assert odds.quota_snapshot()['used'] == 0


def test_final_allowed_request_updates_shared_ceiling(monkeypatch):
    monkeypatch.setattr(odds, '_backoff_until', 0)
    monkeypatch.setattr(odds, '_quota', {'used': 399, 'remaining': 101, 'checked_at': data.now_utc().isoformat()})
    monkeypatch.setenv('ODDS_MONTHLY_CREDIT_LIMIT', '400')
    class Unavailable:
        status_code = 404
        headers = {'x-requests-used': '400', 'x-requests-remaining': '100'}
    calls = []
    monkeypatch.setattr(odds.requests, 'get', lambda *a, **k: calls.append(a) or Unavailable())
    odds.request('/events/test/odds', {}, 'test-only-non-secret')
    result = odds.request('/events/test/odds', {}, 'test-only-non-secret')
    assert len(calls) == 1
    assert 'monthly' in result['error']


def test_counter_respects_site_ceiling_provider_balance_and_unknown_values(monkeypatch):
    monkeypatch.setenv('ODDS_MONTHLY_CREDIT_LIMIT', '400')
    now = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
    quota = {'used': 35, 'remaining': 465, 'checked_at': now.isoformat()}
    status = odds.credit_status(quota, now)
    assert status['site_remaining'] == 365
    assert status['api_remaining'] == 465
    assert status['reset_date'].isoformat() == '2027-01-01'
    assert status['reset_days'] == 13
    assert odds.credit_status({**quota, 'remaining': 3}, now)['site_remaining'] == 3
    assert odds.credit_status({**quota, 'used': 405}, now)['site_remaining'] == 0
    for invalid in [{}, {**quota, 'used': -1}, {**quota, 'used': 'unknown'},
                    {**quota, 'checked_at': '2026-11-30T23:59:00+00:00'}]:
        assert odds.credit_status(invalid, now)['site_remaining'] is None


@pytest.mark.parametrize('current,reset,days', [
    ('2027-01-01', '2027-01-01', 0),
    ('2027-01-31', '2027-02-01', 1),
    ('2028-02-28', '2028-03-01', 2),
    ('2028-12-31', '2029-01-01', 1),
])
def test_reset_calendar_handles_first_day_leap_year_and_year_end(current, reset, days):
    now = datetime.fromisoformat(current).replace(tzinfo=timezone.utc)
    status = odds.credit_status({}, now)
    assert status['reset_date'].isoformat() == reset
    assert status['reset_days'] == days


def test_free_usage_discovery_is_shared_and_cached(monkeypatch):
    st.cache_data.clear()
    calls = []
    def unavailable(path, params, key):
        calls.append(path)
        return {'error': 'Explicit provider outage in test'}
    monkeypatch.setattr(odds, 'request', unavailable)
    for _ in range(2):
        prop_ui.get_events('test-only-non-secret')
    assert calls == ['/events']
    st.cache_data.clear()


def test_failed_usage_response_does_not_refresh_old_counter_timestamp(monkeypatch):
    old = '2026-11-30T23:59:00+00:00'
    monkeypatch.setattr(odds, '_quota', {'used': 35, 'remaining': 465, 'checked_at': old})
    monkeypatch.setattr(odds, '_backoff_until', 0)
    class Rejected:
        status_code = 401
        headers = {}
    monkeypatch.setattr(odds.requests, 'get', lambda *a, **k: Rejected())
    odds.request('/events', {}, 'test-only-non-secret')
    assert odds.quota_snapshot()['checked_at'] == old
