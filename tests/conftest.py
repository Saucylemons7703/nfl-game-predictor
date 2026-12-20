from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

import data

NOW = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
FIXTURES = Path(__file__).with_name('fixtures')


@pytest.fixture
def feeds():
    files = {'games': 'games', 'teams': 'teams', 'stats': 'team_stats',
             'rosters': 'rosters', 'injuries': 'injuries', 'weekly_players': 'player_weekly'}
    sources = {}
    for name, filename in files.items():
        sources[name] = {'rows': pd.read_csv(FIXTURES / f'{filename}.csv').to_dict('records'),
                         'updated_at': None, 'fetched_at': NOW.isoformat(), 'error': None}
    for name in ('players', 'stadiums'):
        sources[name] = {'rows': [], 'updated_at': None, 'fetched_at': NOW.isoformat(),
                         'error': 'Feed not included in this test subset'}
    return sources


@pytest.fixture
def games(feeds):
    return data.season_games(feeds['games']['rows'], 2026)


@pytest.fixture
def archive_case(feeds, games, monkeypatch):
    """Simulate a pregame read by removing one real final's outcome fields.

    This only exercises recording logic; it is never a claimed historical log.
    Source football statistics stay unchanged and nothing is shipped as a demo.
    """
    def build(game_id='2026_15_SF_LAC'):
        final = next(g for g in games if g['game_id'] == game_id)
        clock = [final['kickoff'] - timedelta(hours=2)]
        sources = deepcopy(feeds)
        # Preserve actual historical games needed for the model, plus this target.
        sources['games']['rows'] = [r for r in sources['games']['rows']
            if r['game_id'] == game_id or pd.notna(r['home_score'])]
        target = next(r for r in sources['games']['rows'] if r['game_id'] == game_id)
        target['home_score'] = target['away_score'] = None
        for feed in sources.values():
            feed['fetched_at'] = clock[0].isoformat()
        monkeypatch.setattr(data, 'now_utc', lambda: clock[0])
        return {'sources': sources, 'final': final, 'clock': clock, 'version': 'ec699e5fca3abbd805cda48f69b7389da452883e'}
    return build
