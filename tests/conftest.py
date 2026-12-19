from datetime import datetime, timezone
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
