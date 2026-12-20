"""Interface checks use real source snapshots, without internet or odds credits."""
from copy import deepcopy
from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest

import assets
import carousel
import data
import prop_ui
import recap_ui
from conftest import NOW

APP = Path(__file__).resolve().parents[1] / 'app.py'


def offline(monkeypatch, feeds):
    st.cache_data.clear()
    monkeypatch.setattr(data, 'now_utc', lambda: NOW)
    monkeypatch.setattr(data, 'load_sources', lambda season: feeds)
    monkeypatch.setattr(assets, 'images', lambda urls: {})
    monkeypatch.setattr(assets, 'portraits', lambda people: {})
    monkeypatch.setattr(recap_ui, 'get_sources', lambda season: {
        'teams':feeds['stats'], 'players':feeds['weekly_players'], 'metadata':feeds['teams']})
    monkeypatch.setattr(prop_ui, 'configured_key', lambda: '')
    monkeypatch.setattr(prop_ui, 'get_events', lambda key: {'error': 'Offline usage check unavailable'})


def group(app, key):
    return next(item for item in app.get('button_group') if item.key == key)


def test_scheduled_custom_and_simulation_controls(monkeypatch, feeds):
    offline(monkeypatch, feeds)
    payloads = []
    monkeypatch.setattr(carousel, 'render', lambda games, selected, key: payloads.append(games))
    app = AppTest.from_file(APP).run(timeout=20)
    assert not app.exception
    assert group(app, 'matchup_mode').value == 'Scheduled games'
    assert len(payloads[-1]) == 16
    assert any('Final' in row['status'] for row in payloads[-1])
    assert not app.tabs
    assert 'Player Lines' not in [item.label for item in app.expander]
    assert any(item.value == '#### Player Lines' for item in app.markdown)
    assert not [x for x in app.selectbox if x.label == 'Stadium']
    assert next(x for x in app.selectbox if x.label == 'Team form').value == 'Season to date'
    app.selectbox(key='game_finder').set_value('2026_15_SF_LAC').run()
    assert not app.exception
    assert 'Final score' in ''.join(item.value for item in app.get('html'))
    assert not any('locked' in message.value.lower() for message in app.info)
    assert not any(item.value == '#### Player Lines' for item in app.markdown)
    group(app, 'matchup_mode').set_value('Custom matchup').run()
    assert not app.exception
    assert app.selectbox(key='custom_first').value != app.selectbox(key='custom_second').value
    assert not any(item.value == '#### Player Lines' for item in app.markdown)
    before = (app.selectbox(key='custom_first').value, app.selectbox(key='custom_second').value)
    app.button(key='swap_teams').click().run()
    assert (app.selectbox(key='custom_first').value, app.selectbox(key='custom_second').value) == before[::-1]
    app.session_state['outcomes'] = True
    app.run()
    app.button(key='run_simulation').click().run()
    assert not app.exception
    assert sum(app.session_state['simulation']['bins'].values()) == 10000
    assert 'Within 3 points' in ''.join(item.value for item in app.get('html'))
    st.cache_data.clear()


def test_source_outage_is_an_explicit_error(monkeypatch):
    st.cache_data.clear()
    def fail(season):
        raise RuntimeError('The schedule feed could not be reached.')
    monkeypatch.setattr(data, 'load_sources', fail)
    app = AppTest.from_file(APP).run(timeout=15)
    assert not app.exception
    assert 'could not be reached' in app.error[0].value
    st.cache_data.clear()


def test_open_page_cannot_save_a_new_prediction_at_kickoff(monkeypatch, feeds, games):
    offline(monkeypatch, feeds)
    clock = [NOW]
    monkeypatch.setattr(data, 'now_utc', lambda: clock[0])
    app = AppTest.from_file(APP)
    app.session_state['outcomes'] = True
    app.run(timeout=20)
    app.selectbox(key='game_finder').set_value('2026_15_CHI_BUF').run()
    app.button(key='run_simulation').click().run()
    assert not app.exception
    before = deepcopy(app.session_state['pregame_snapshots']['2026_15_CHI_BUF'])
    clock[0] = next(g['kickoff'] for g in games if g['game_id'] == '2026_15_CHI_BUF')
    app.button(key='run_simulation').click().run()
    assert not app.exception
    assert app.button(key='run_simulation').disabled
    assert app.session_state['pregame_snapshots']['2026_15_CHI_BUF'] == before
    st.cache_data.clear()


def test_visible_player_lines_keep_selected_game_and_do_not_poll(monkeypatch, feeds):
    offline(monkeypatch, feeds)
    monkeypatch.setattr(prop_ui, 'configured_key', lambda: 'test-only-non-secret')
    calls = []
    def unavailable(game, market, book, *args):
        calls.append((game['game_id'], market, book))
        return {'error': 'Provider unavailable'}
    monkeypatch.setattr(prop_ui, 'load_response', unavailable)
    app = AppTest.from_file(APP).run(timeout=20)
    assert not app.exception
    assert not calls
    assert any('shared API credit' in item.value for item in app.warning)
    html = ''.join(item.value for item in app.get('html'))
    assert 'SHARED SITE CREDITS AVAILABLE' in html
    assert 'API CREDITS REMAINING' in html
    assert 'January 1, 2027' in html
    app.run()
    assert not calls
    app.button(key='load_predictions').click().run()
    assert len(calls) == 1
    app.run()
    assert len(calls) == 1
    app.selectbox(key='game_finder').set_value('2026_15_CHI_BUF').run()
    assert len(calls) == 1
    app.button(key='load_predictions').click().run()
    assert calls[-1][0] == '2026_15_CHI_BUF'
    group(app, 'prop_category').set_value('Receiving yards').run()
    assert calls[-1][1] == 'player_pass_yds'
    app.button(key='load_predictions').click().run()
    assert calls[-1][:2] == ('2026_15_CHI_BUF', 'player_reception_yds')
    app.selectbox(key='game_finder').set_value('2026_15_CIN_CAR').run()
    group(app, 'prop_category').set_value('Rushing yards').run()
    assert calls[-1][0] == '2026_15_CHI_BUF'
    app.button(key='load_predictions').click().run()
    assert calls[-1][:2] == ('2026_15_CIN_CAR', 'player_rush_yds')
    assert app.session_state['selected_game_id'] == '2026_15_CIN_CAR'
    before = len(calls)
    app.selectbox(key='advanced_2026_15_CIN_CAR_form').set_value('Last 5 games').run()
    assert len(calls) == before
    app.selectbox(key='prop_book').set_value('FanDuel').run()
    assert len(calls) == before
    assert app.session_state['approved_line_request'] is None
    app.button(key='load_predictions').click().run()
    assert calls[-1][2] == 'fanduel'
    before = len(calls)
    app.selectbox(key='prop_book').set_value('DraftKings').run()
    assert len(calls) == before
    assert app.session_state['approved_line_request'] is None
    app.run()
    assert len(calls) == before
    # Changing modes removes the picker widget, but preserves the chosen game.
    group(app, 'matchup_mode').set_value('Custom matchup').run()
    assert len(calls) == before
    group(app, 'matchup_mode').set_value('Scheduled games').run()
    assert app.selectbox(key='game_finder').value == '2026_15_CIN_CAR'
    assert len(calls) == before
    app.button(key='load_predictions').click().run()
    assert calls[-1][0] == '2026_15_CIN_CAR'
    assert len(calls) == before + 1
    html = ''.join(item.value for item in app.get('html'))
    assert 'Last 5 games' in html
    assert 'W = win · L = loss · T = tie · oldest → newest' in html
    assert not app.exception
    st.cache_data.clear()


def test_advanced_reset_restores_actual_defaults(monkeypatch, feeds):
    offline(monkeypatch, feeds)
    app = AppTest.from_file(APP).run(timeout=20)
    app.selectbox(key='game_finder').set_value('2026_15_CHI_BUF').run()
    prefix = 'advanced_2026_15_CHI_BUF_'
    app.selectbox(key=prefix+'form').set_value('Last 5 games').run()
    group(app, prefix+'home').set_value('Neutral').run()
    app.toggle(key=prefix+'manual_weather').set_value(True).run()
    app.slider(key=prefix+'wind').set_value(35).run()
    assert not app.exception
    app.button(key='reset_2026_15_CHI_BUF').click().run()
    assert not app.exception
    assert app.selectbox(key=prefix+'form').value == 'Season to date'
    assert group(app, prefix+'home').value == 'BUF home'
    assert group(app, prefix+'roof').value == 'Automatic'
    assert app.toggle(key=prefix+'manual_weather').value is False
    st.cache_data.clear()
