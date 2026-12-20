"""Use real completed-game box scores; never reconstruct a past prediction."""

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import assets
import carousel
import data
import game_recap as recap
import odds
import prediction_archive as archive
import prop_ui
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
    assert dict(stats)['PASS YDS'] == 296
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


def test_offensive_role_cards_show_all_requested_stats_even_when_zero(box_score):
    people = recap.players_for_game(box_score['players']['rows'], GAME_ID, 'BUF')
    quarterback = next(p for p in people if p['player_display_name'] == 'Josh Allen')
    stats, details = recap.statline(quarterback, 'Offense')
    assert dict(stats) == {'CMP/ATT':'17/28', 'PASS YDS':296, 'PASS TD':4, 'INT':1}
    running_back = next(p for p in people if p['player_display_name'] == 'James Cook')
    assert set(dict(recap.statline(running_back, 'Offense')[0])) == {'RUSH YDS','CARRIES','RUSH TD'}
    receiver = next(p for p in people if p['player_display_name'] == 'Khalil Shakir')
    assert set(dict(recap.statline(receiver, 'Offense')[0])) == {'REC YDS','CATCHES','REC TD'}


def test_defensive_cards_show_the_actual_plays_for_each_role(box_score):
    people = recap.players_for_game(box_score['players']['rows'], GAME_ID, 'CHI')
    lineman = next(p for p in people if p['player_display_name'] == 'Montez Sweat')
    stats, details = recap.statline(lineman, 'Defense')
    assert stats == [('SACKS',2), ('TFL',2), ('QB HITS',2), ('TACKLES',3)]
    assert not details
    safety = next(p for p in people if p['player_display_name'] == 'Dillon Thieneman')
    stats, details = recap.statline(safety, 'Defense')
    assert stats == [('INT',1), ('PASSES DEF',1), ('TACKLES',5)]
    assert not details
    linebacker = next(p for p in box_score['players']['rows']
                      if p['game_id'] == GAME_ID and p['player_display_name'] == 'Terrel Bernard')
    assert recap.statline(linebacker, 'Defense')[0] == [('TACKLES',10)]


def test_defensive_scoring_plays_and_forced_fumbles_stand_out(box_score):
    rare = pd.read_csv(FIXTURES / 'defensive_highlights.csv').to_dict('records')
    touchdown = next(p for p in rare if p['def_tds'] > 0)
    assert recap.statline(touchdown, 'Defense')[0][0] == ('DEF TD',touchdown['def_tds'])
    safety = next(p for p in rare if p['def_safeties'] > 0)
    assert ('SAFETIES',safety['def_safeties']) in recap.statline(safety, 'Defense')[0]
    lineman = next(p for p in box_score['players']['rows']
                   if p['player_display_name'] == 'Khalil Mack')
    stats, details = recap.statline(lineman, 'Defense')
    assert ('FORCED FUMBLES',lineman['def_fumbles_forced']) in stats
    assert all(value > 0 for label, value in stats)
    # Busy performances keep other real contributions below four large tiles.
    assert len(stats) <= 4
    assert all(isinstance(detail,str) for detail in details)


def test_missing_defensive_fields_do_not_turn_into_zero_stats(box_score):
    person = next(p for p in box_score['players']['rows']
                  if p['game_id'] == GAME_ID and p['player_display_name'] == 'Montez Sweat')
    missing = {**person, 'def_tackles_for_loss':None, 'def_sacks':float('nan')}
    stats, _ = recap.statline(missing, 'Defense')
    assert dict(stats) == {'QB HITS':2, 'TACKLES':3}
    unavailable = {key:None for key in person}
    assert recap.statline(unavailable, 'Defense') == ([('TACKLES',None)], [])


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


def test_results_button_opens_the_correct_game_in_app(monkeypatch, box_score):
    games = data.season_games(box_score['games']['rows'], 2026)
    rows = archive.compare(games, {}, AFTER)
    index = next(i for i, row in enumerate(rows) if row['game']['game_id'] == GAME_ID)
    parameters = {}
    monkeypatch.setattr(st, 'query_params', parameters)
    monkeypatch.setattr(st, 'session_state', {'results_open_game': {'row':index, 'label':'View game →'}})
    results_ui.open_game(rows, 2026, (2026, 'REG', 15))
    assert parameters == {'view':'results', 'game':GAME_ID, 'season':2026, 'week':'REG-15'}
    parameters.clear()
    rows[index]['final_valid'] = False
    results_ui.open_game(rows, 2026, 'All weeks')
    assert parameters == {}


def test_carousel_finals_replace_forecasts_without_changing_views(monkeypatch, box_score, feeds):
    st.cache_data.clear()
    sources = deepcopy(feeds)
    finals = {row['game_id']: row for row in box_score['games']['rows']}
    sources['games']['rows'] = [finals.get(row['game_id'], row) for row in sources['games']['rows']]
    monkeypatch.setattr(data, 'now_utc', lambda: AFTER)
    monkeypatch.setattr(data, 'load_sources', lambda season: sources)
    monkeypatch.setattr(recap_ui, 'get_sources', lambda season: box_score)
    monkeypatch.setattr(assets, 'images', lambda urls: {})
    monkeypatch.setattr(assets, 'portraits', lambda people: {})
    monkeypatch.setattr(odds, 'request', lambda *a, **k: pytest.fail('Inline recap requested odds'))
    payloads, props = [], []
    monkeypatch.setattr(carousel, 'render', lambda games, selected, key: payloads.append((games,selected)))
    monkeypatch.setattr(prop_ui, 'render', lambda *args: props.append(args[0]['game_id']))
    app = AppTest.from_file(APP)
    app.session_state['selected_game_id'] = GAME_ID
    app.run(timeout=20)
    assert not app.exception
    html = ''.join(item.value for item in app.get('html'))
    assert 'Final score' in html and 'Josh Allen' in html
    assert payloads[-1][1] == GAME_ID and len(payloads[-1][0]) == 16
    assert not props and not app.query_params
    assert not any(item.label == 'Advanced settings' for item in app.expander)
    assert not any('locked' in message.value.lower() for message in app.info)
    assert not any(button.key == 'back_to_results' for button in app.button)
    side = next(item for item in app.get('button_group') if item.key == 'recap_side')
    side.set_value('Defense').run()
    assert not app.exception
    assert app.session_state['selected_game_id'] == GAME_ID
    assert 'Dillon Thieneman' in ''.join(item.value for item in app.get('html'))
    next(item for item in app.selectbox if item.label == 'Find a matchup').set_value('2026_15_CIN_CAR').run(timeout=20)
    assert not app.exception
    assert 'MATCHUP FORECAST' in ''.join(item.value for item in app.get('html'))
    assert any(item.label == 'Advanced settings' for item in app.expander)
    assert props == ['2026_15_CIN_CAR']
    next(item for item in app.selectbox if item.label == 'Find a matchup').set_value(GAME_ID).run(timeout=20)
    assert not app.exception
    assert 'Final score' in ''.join(item.value for item in app.get('html'))
    assert props == ['2026_15_CIN_CAR'] and not app.query_params
    st.cache_data.clear()
