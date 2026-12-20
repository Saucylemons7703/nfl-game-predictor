"""Use real completed-game box scores; never reconstruct a past prediction."""

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import assets
import data
import game_recap as recap
import odds
import recap_ui
import results_ui
from conftest import FIXTURES


AFTER = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)
GAME_ID = '2026_15_CHI_BUF'
APP = Path(__file__).resolve().parents[1] / 'app.py'


@pytest.fixture
def box_score():
    result = {}
    for name, filename in [('games', 'recap_games'), ('teams', 'recap_teams'),
                           ('players', 'recap_players'), ('metadata', 'teams')]:
        result[name] = {'rows': pd.read_csv(FIXTURES / f'{filename}.csv').to_dict('records'),
                        'fetched_at': AFTER.isoformat(), 'error': None}
    return result


def test_team_totals_use_net_passing_and_reported_zero_turnovers(box_score):
    rows = box_score['teams']['rows']
    assert recap.team_stats(rows, GAME_ID, 'CHI') == {'Total offense': 465, 'Net passing yards': 350,
                                                    'Rushing yards': 115, 'Turnovers': 0}
    assert recap.team_stats(rows, GAME_ID, 'BUF') == {'Total offense': 444, 'Net passing yards': 275,
                                                    'Rushing yards': 169, 'Turnovers': 1}
    missing = deepcopy(rows)
    next(r for r in missing if r['game_id'] == GAME_ID and r['team'] == 'BUF')['sack_yards_lost'] = None
    assert recap.team_stats(missing, GAME_ID, 'BUF')['Total offense'] is None
    assert all(value is None for value in recap.team_stats([], GAME_ID, 'BUF').values())


def test_highlights_use_the_selected_game_and_team_not_current_rosters(box_score):
    people = recap.players_for_game(box_score['players']['rows'], GAME_ID, 'BUF')
    offense = recap.offense_leaders(people)
    defense = recap.defense_leaders(people)
    assert len(offense) == len(defense) == 3
    assert offense[0]['player_display_name'] == 'Josh Allen'
    assert all(p['team'] == 'BUF' and p['game_id'] == GAME_ID for p in offense + defense)
    assert not {p['player_id'] for p in offense} & {p['player_id'] for p in defense}
    # Use the source game's team even if a player has since changed teams.
    assert any(p['player_display_name'] == 'DJ Moore' for p in people)
    stats, details = recap.statline(offense[0], 'Offense')
    assert stats[0] == ('PASS YDS', 296)
    assert all(label not in ('TACKLES', 'SACKS') for label, value in stats)
    assert any('rush yds' in item for item in details)
    chicago = recap.players_for_game(box_score['players']['rows'], GAME_ID, 'CHI')
    assert recap.defense_leaders(chicago)[0]['player_display_name'] == 'Dillon Thieneman'
    repeated = box_score['players']['rows'] + [offense[0]]
    assert offense[0]['player_id'] not in {p['player_id'] for p in recap.players_for_game(repeated, GAME_ID, 'BUF')}


def test_fractional_sacks_and_missing_values_stay_distinct(box_score):
    fractional = next(p for p in box_score['players']['rows'] if p['game_id'] == GAME_ID and p['def_sacks'] == .5)
    stats, _ = recap.statline(fractional, 'Defense')
    assert ('SACKS', .5) in stats
    assert recap.display(.5) == '0.5'
    assert recap.display(0) == '0' and recap.display(None) == '—'
    assert recap.number({'x': float('nan')}, 'x') is None
    assert recap.number({'x': True}, 'x') is None


def open_recap(monkeypatch, box_score, game_id=GAME_ID):
    st.cache_data.clear()
    monkeypatch.setattr(data, 'now_utc', lambda: AFTER)
    monkeypatch.setattr(results_ui, 'get_schedule', lambda: box_score['games'])
    monkeypatch.setattr(recap_ui, 'get_sources', lambda season: box_score)
    monkeypatch.setattr(assets, 'images', lambda urls: {})
    monkeypatch.setattr(assets, 'portraits', lambda people: {})
    monkeypatch.setattr(odds, 'request', lambda *a, **k: pytest.fail('Recap requested betting odds'))
    monkeypatch.setattr(results_ui, 'get_archive', lambda *a: pytest.fail('Recap depended on the prediction archive'))
    app = AppTest.from_file(APP)
    app.query_params.update({'view': 'results', 'game': game_id, 'season': '2026', 'week': 'all'})
    return app


def test_deep_link_and_toggle_work_without_any_saved_prediction(monkeypatch, box_score):
    app = open_recap(monkeypatch, box_score).run(timeout=20)
    assert not app.exception
    html = ''.join(item.value for item in app.get('html'))
    assert 'Final score' in html and '<strong>28</strong>' in html and '<strong>34</strong>' in html
    assert 'Josh Allen' in html and 'Caleb Williams' in html
    assert html.count('<article class="recap-player"') == 6
    side = next(item for item in app.get('button_group') if item.key == 'recap_side')
    side.set_value('Defense').run()
    assert not app.exception
    html = ''.join(item.value for item in app.get('html'))
    assert 'Dillon Thieneman' in html and 'Josh Allen' not in html
    assert html.count('<article class="recap-player"') == 6
    st.cache_data.clear()


@pytest.mark.parametrize('game_id', ['invalid-game', '2026_15_BUF_CHI'])
def test_unknown_game_links_fail_without_loading_stats(monkeypatch, box_score, game_id):
    app = open_recap(monkeypatch, box_score, game_id)
    monkeypatch.setattr(recap_ui, 'get_sources', lambda *a: pytest.fail('Invalid game requested stats'))
    app.run(timeout=15)
    assert not app.exception
    assert any('could not be found' in item.value for item in app.info)


def test_missing_box_score_keeps_the_final_and_never_fills_fake_players(monkeypatch, box_score):
    app = open_recap(monkeypatch, box_score)
    box_score['players']['rows'] = []
    box_score['teams']['rows'] = []
    app.run(timeout=15)
    assert not app.exception
    html = ''.join(item.value for item in app.get('html'))
    assert '<strong>34</strong>' in html and 'Final score' in html
    assert '<article class="recap-player"' not in html
    assert any('Team stats are still updating' in item.value for item in app.info)


def test_back_to_results_restores_the_origin_week(monkeypatch, box_score):
    app = open_recap(monkeypatch, box_score).run(timeout=20)
    monkeypatch.setattr(results_ui, 'get_archive', lambda season: {
        'document': {'predictions': {}}, 'found': False, 'error': None})
    app.button(key='back_to_results').click().run(timeout=20)
    assert not app.exception
    assert 'game' not in app.query_params
    assert app.selectbox(key='results_week_2026').value == 'All weeks'
    assert not any(button.key == 'back_to_results' for button in app.button)
    st.cache_data.clear()
