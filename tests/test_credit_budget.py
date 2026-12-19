"""Public hosting budget checks never call the real odds provider."""

import odds


def test_paid_calls_stop_at_owner_ceiling_without_http(monkeypatch):
    monkeypatch.setattr(odds, '_backoff_until', 0)
    monkeypatch.setattr(odds, '_quota', {'used': 400, 'remaining': 100})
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
    monkeypatch.setattr(odds, '_quota', {'used': 399, 'remaining': 101})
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
