"""Real source fixtures; transport errors and clocks are simulated explicitly."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

import assets
import data
import odds
import prop_ui
import settings
from conftest import FIXTURES, NOW


def test_official_venue_and_missing_weather_are_not_invented(games, monkeypatch):
    monkeypatch.setattr(data, 'now_utc', lambda: NOW)
    game = next(g for g in games if g['game_id'] == '2026_15_SEA_PHI')
    venue = settings.venue_info(game, games, 'PHI', [])
    assert venue['id'] == game['stadium_id']
    assert venue['name'] == game['stadium']
    unknown = venue.copy()
    unknown['indoor'] = None
    values, label, forecast = settings.actual_conditions(game, unknown)
    assert values == {}
    assert 'unconfirmed' in label
    assert forecast is None
    indoor = venue.copy()
    indoor['indoor'] = True
    values, label, forecast = settings.actual_conditions(game, indoor)
    assert values == {'indoor': True}
    assert forecast is None
    monkeypatch.setattr(data, 'now_utc', lambda: game['kickoff'])
    monkeypatch.setattr(settings, 'get_forecast', lambda *args: pytest.fail('A locked game fetched a forecast'))
    values, label, forecast = settings.actual_conditions(game, venue)
    assert forecast is None


def test_small_portraits_keep_verified_source_ids():
    source = json.loads((FIXTURES / 'portrait.json').read_text())
    person = {'headshot_url': source['original_url'], 'espn_id': source['espn_id']}
    urls = assets.portrait_urls(person)
    assert urls[0] == source['source_url']
    assert 'w_320,h_240' in urls[0]
    assert urls[0].rsplit('/', 1)[-1] == source['original_url'].rsplit('/', 1)[-1]
    assert str(source['espn_id']) in urls[1]
    assert len(source['image']) < 100_000


def test_image_cache_survives_memory_reset_and_retries_failures(monkeypatch, tmp_path):
    source = json.loads((FIXTURES / 'portrait.json').read_text())
    monkeypatch.setattr(assets, 'IMAGE_CACHE', tmp_path)
    monkeypatch.setattr(assets, '_images', {})
    clock = [1000.0]
    monkeypatch.setattr(assets, 'time', lambda: clock[0])
    monkeypatch.setattr(assets, 'monotonic', lambda: clock[0])
    calls = []
    monkeypatch.setattr(data, 'fetch_logo', lambda url: calls.append(url) or source['image'])
    assert assets.image(source['source_url']) == source['image']
    assets._images.clear()
    assert assets.image(source['source_url']) == source['image']
    assert len(calls) == 1
    monkeypatch.setattr(data, 'fetch_logo', lambda url: calls.append(url) or '')
    assert assets.image(source['original_url']) == ''
    assert assets.image(source['original_url']) == ''
    assert len(calls) == 2
    clock[0] += 91
    assert assets.image(source['original_url']) == ''
    assert len(calls) == 3


def test_public_feed_cache_is_fresh_only_and_read_only_safe(monkeypatch, tmp_path):
    cache = tmp_path / 'feeds'
    monkeypatch.setattr(data, 'FEED_CACHE', cache)
    calls = []
    class Response:
        text = (FIXTURES / 'teams.csv').read_text()
        headers = {}
        def raise_for_status(self):
            pass
    monkeypatch.setattr(data.requests, 'get', lambda *args, **kwargs: calls.append(args[0]) or Response())
    url = 'https://raw.githubusercontent.com/nflverse/nflverse-pbp/master/teams_colors_logos.csv'
    first = data.fetch_csv(url)
    assert data.fetch_csv(url) == first
    assert len(calls) == 1
    path, = cache.glob('*.json')
    expired = json.loads(path.read_text())
    expired['fetched_at'] = (datetime.now(timezone.utc) - timedelta(seconds=901)).isoformat()
    path.write_text(json.dumps(expired))
    data.fetch_csv(url)
    assert len(calls) == 2
    blocked = tmp_path / 'not-a-directory'
    blocked.write_text('file')
    monkeypatch.setattr(data, 'FEED_CACHE', blocked)
    assert data.fetch_csv(url)['rows'] == first['rows']


def test_real_documentation_line_has_one_clear_no_lean_card(monkeypatch):
    payload = json.loads((FIXTURES / 'odds_documentation.json').read_text())
    quote, = odds.quotes_from_event(payload, 'player_pass_tds', 'draftkings')
    game = {'home_team': 'ATL', 'away_team': 'ARI', 'kickoff': datetime.fromisoformat(payload['commence_time'].replace('Z', '+00:00'))}
    monkeypatch.setattr(data, 'now_utc', lambda: NOW)
    html = prop_ui.card_html(quote, None, {'error': 'No current verified stats'}, game, NOW.isoformat(), timezone.utc, 'Passing TDs')
    assert html.count('NO LEAN') == 1
    assert 'player-card no-lean' in html
    assert 'Your lean' not in html and 'Your pick' not in html
    assert 'BOOK LINE' in html and 'MODEL ESTIMATE' in html
    assert 'David Blough' in html


def test_delayed_event_lookup_cannot_spend_credits_after_kickoff(monkeypatch, feeds):
    event = json.loads((FIXTURES / 'odds_documentation.json').read_text())
    game = {'game_id': '2022_17_ARI_ATL', 'home_team': 'ATL', 'away_team': 'ARI',
            'kickoff': datetime.fromisoformat(event['commence_time'].replace('Z', '+00:00'))}
    teams = {row['team_abbr']: row for row in feeds['teams']['rows']}
    clock = [game['kickoff'] - timedelta(seconds=1)]
    monkeypatch.setattr(data, 'now_utc', lambda: clock[0])
    def delayed_events(key):
        clock[0] = game['kickoff']
        return {'data': [event], 'error': None}
    monkeypatch.setattr(prop_ui, 'get_events', delayed_events)
    monkeypatch.setattr(prop_ui, 'get_lines', lambda *args: pytest.fail('Market credits spent after kickoff'))
    assert 'locked' in prop_ui.load_response(game, 'player_pass_tds', 'draftkings', teams, 'test-only-non-secret')['error']
