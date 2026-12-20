"""The Results page reads stored snapshots; it never generates or spends on them."""

import json
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import assets
import data
import prediction_archive as archive
import prop_ui
import results_ui
from conftest import NOW


APP = Path(__file__).resolve().parents[1] / 'app.py'


def setup(monkeypatch, feeds, document, found=True, error=None):
    st.cache_data.clear()
    monkeypatch.setattr(data, 'now_utc', lambda: NOW)
    monkeypatch.setattr(results_ui, 'get_schedule', lambda: feeds['games'])
    monkeypatch.setattr(results_ui, 'get_archive', lambda season: {
        'document': document, 'found': found, 'error': error, 'fetched_at': NOW.isoformat()})
    monkeypatch.setattr(prop_ui, 'get_events', lambda *a: pytest.fail('Results checked odds usage'))
    monkeypatch.setattr(assets, 'images', lambda *a: pytest.fail('Results downloaded matchup logos'))
    app = AppTest.from_file(APP)
    app.session_state['page_view'] = 'Results'
    return app


def test_results_show_only_saved_forecasts_and_preserve_time_version(monkeypatch, feeds, archive_case, tmp_path):
    case = archive_case()
    archive.record(tmp_path, case['version'], case['sources'], lambda: case['clock'][0])
    document = json.loads((tmp_path / 'predictions' / '2026.json').read_text())
    app = setup(monkeypatch, feeds, document).run(timeout=20)
    assert not app.exception
    table = app.dataframe[0].value
    row = table[table['Matchup (away @ home)'] == 'SF @ LAC'].iloc[0]
    assert row['Final score'] == '31 – 21'
    assert row['Predicted score'] != '—'
    assert 'pick' in row['Result'].lower()
    missing = table[table['Matchup (away @ home)'] != 'SF @ LAC']
    assert all(missing['Predicted score'] == '—')
    assert app.metric[0].value in ('100.0%', '0.0%')
    assert app.dataframe[1].value.iloc[0]['Model version'] == case['version']
    assert not app.get('button_group') or all(g.key != 'prop_category' for g in app.get('button_group'))
    st.cache_data.clear()


def test_no_archive_shows_no_accuracy_and_no_backfill(monkeypatch, feeds):
    app = setup(monkeypatch, feeds, archive.empty_document(2026), found=False).run(timeout=20)
    assert not app.exception
    assert all(item.value == '—' for item in app.metric)
    assert all(app.dataframe[0].value['Predicted score'] == '—')
    assert any('No prediction archive' in item.value for item in app.info)
    table = app.dataframe[0].value
    final = table[table['Matchup (away @ home)'] == 'SF @ LAC'].iloc[0]
    assert 'game=2026_15_SF_LAC' in final['Game recap']
    assert table[table['Result'] == 'Upcoming']['Game recap'].isna().all()
    st.cache_data.clear()


def test_unreachable_archive_does_not_falsely_label_games_not_recorded(monkeypatch, feeds):
    app = setup(monkeypatch, feeds, None, error='Archive transport failed').run(timeout=20)
    assert not app.exception
    assert app.warning[0].value == 'Archive transport failed'
    assert not app.metric
    table = app.dataframe[0].value
    final = table[table['Matchup (away @ home)'] == 'SF @ LAC'].iloc[0]
    assert final['Result'] == 'Prediction archive unavailable'
    assert final['Game recap']
    assert 'Not recorded' not in set(table['Result'])
    st.cache_data.clear()
