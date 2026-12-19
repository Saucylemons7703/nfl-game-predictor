"""Interface checks with real source snapshots; no internet or API credits."""

from copy import deepcopy
from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest

import data
from conftest import NOW

APP = Path(__file__).resolve().parents[1] / 'app.py'


def test_scheduled_custom_and_simulation_controls(monkeypatch, feeds):
    st.cache_data.clear()
    monkeypatch.setattr(data, 'now_utc', lambda: NOW)
    monkeypatch.setattr(data, 'load_sources', lambda season: feeds)
    monkeypatch.setattr(data, 'load_logos', lambda urls: {})
    app = AppTest.from_file(APP).run(timeout=20)
    assert not app.exception
    assert app.radio(key='matchup_mode').value == 'Scheduled games'
    assert len([b for b in app.button if (b.key or '').startswith('fixture_')]) == 16
    app.button(key='fixture_2026_15_SF_LAC').click().run()
    assert not app.exception
    assert app.button(key='run_simulation').disabled
    assert any('locked' in message.value.lower() for message in app.info)
    app.radio(key='matchup_mode').set_value('Custom matchup').run()
    assert not app.exception
    assert app.selectbox(key='custom_first').value != app.selectbox(key='custom_second').value
    app.button(key='run_simulation').click().run()
    assert not app.exception
    assert sum(app.session_state['simulation']['bins'].values()) == 10000
    app.selectbox(key='custom_first').set_value('KC').run()
    assert not app.exception
    assert app.selectbox(key='custom_second').value != 'KC'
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
    st.cache_data.clear()
    clock = [NOW]
    monkeypatch.setattr(data, 'now_utc', lambda: clock[0])
    monkeypatch.setattr(data, 'load_sources', lambda season: feeds)
    monkeypatch.setattr(data, 'load_logos', lambda urls: {})
    app = AppTest.from_file(APP).run(timeout=20)
    app.button(key='fixture_2026_15_CHI_BUF').click().run()
    app.button(key='run_simulation').click().run()
    assert not app.exception
    before = deepcopy(app.session_state['pregame_snapshots']['2026_15_CHI_BUF'])
    clock[0] = next(g['kickoff'] for g in games if g['game_id'] == '2026_15_CHI_BUF')
    # Click the button from the page rendered before kickoff; the server blocks it.
    app.button(key='run_simulation').click().run()
    assert not app.exception
    assert app.button(key='run_simulation').disabled
    assert app.session_state['pregame_snapshots']['2026_15_CHI_BUF'] == before
    st.cache_data.clear()
