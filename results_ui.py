"""Read-only comparisons of saved default forecasts and published final scores."""

import json
import re

import pandas as pd
import streamlit as st

import data
import prediction_archive as archive
import recap_ui
import schedule


@st.cache_data(ttl=900, max_entries=1, show_spinner=False)
def get_schedule():
    return data.fetch_optional(f'{data.RELEASE}/schedules/games.csv')


@st.cache_data(ttl=900, max_entries=4, show_spinner=False)
def get_archive(season):
    return archive.read_public(season)


def local_time(value, zone):
    return archive.utc(value).astimezone(zone).strftime('%b %d, %Y · %I:%M %p %Z') if value else '—'


def change_view():
    if st.session_state.get('page_view') == 'Matchups':
        for key in ('view', 'game', 'season', 'week'):
            st.query_params.pop(key, None)
    else:
        st.query_params['view'] = 'results'


def open_game(rows, season, selected):
    """A table button updates this app's state; it never opens a browser tab."""
    click = st.session_state.get('results_open_game')
    index = click.get('row') if click else None
    if type(index) is int and 0 <= index < len(rows) and rows[index]['final_valid']:
        week = 'all' if selected == 'All weeks' else f'{selected[1]}-{selected[2]}'
        st.query_params.update({'view': 'results', 'game': rows[index]['game']['game_id'],
                                'season': season, 'week': week})


def show_recap(source, game_id, seasons, zone):
    if st.button('Back to results', icon=':material/arrow_back:', key='back_to_results'):
        st.query_params.pop('game', None)
        st.rerun()
    if not re.fullmatch(r'\d{4}_\d{2}_[A-Z0-9]{2,3}_[A-Z0-9]{2,3}', game_id) or int(game_id[:4]) not in seasons:
        st.info('This game could not be found. Return to Results to choose a published matchup.')
        return
    games = data.season_games(source['rows'], int(game_id[:4]))
    game = next((game for game in games if game['game_id'] == game_id), None)
    if game is None:
        st.info('This game could not be found. Return to Results to choose a published matchup.')
    elif not schedule.confirmed_final(game, data.now_utc()):
        st.info('The recap will be available once a confirmed final score is published.')
    else:
        recap_ui.render(game, zone)


def render(current_season, zone):
    source = get_schedule()
    if source.get('error'):
        st.warning('Final-score feed unavailable. Results cannot be verified right now.')
        return
    seasons = sorted({current_season} | {int(row['season']) for row in source['rows']
                     if pd.notna(row.get('season')) and int(row['season']) <= current_season}, reverse=True)
    if st.query_params.get('game'):
        show_recap(source, st.query_params['game'], seasons, zone)
        return
    st.markdown('### Results')
    st.caption('Open a finished game for its final score, team stats and player leaders. Saved default predictions are compared below.')
    requested = st.query_params.get('season', str(current_season))
    initial_season = int(requested) if requested in [str(s) for s in seasons] else current_season
    season = st.selectbox('Results season', seasons, index=seasons.index(initial_season), key='results_season')
    games = data.season_games(source['rows'], season)
    if not games:
        st.info('No published games for this season yet.')
        return
    weeks = schedule.weeks_in_order(games)
    current = schedule.current_week(games, data.now_utc())
    requested_week = st.query_params.get('week')
    options = ['All weeks'] + weeks
    initial_week = next((week for week in weeks if requested_week == f'{week[1]}-{week[2]}'), current)
    if requested_week == 'all':
        initial_week = 'All weeks'
    selected = st.selectbox('Results week', ['All weeks'] + weeks,
        index=options.index(initial_week), key=f'results_week_{season}',
        format_func=lambda key: 'All weeks' if key == 'All weeks' else schedule.week_label(key))
    feed = get_archive(season)
    archive_ok = not feed.get('error')
    if not archive_ok:
        st.warning(feed['error'])
    records = feed['document']['predictions'] if archive_ok else {}
    if archive_ok and not feed['found']:
        st.info('No prediction archive found for this season yet. Finished-game recaps are available below; prediction comparisons begin after a successful recorder run.')
    slate = games if selected == 'All weeks' else [g for g in games if schedule.week_key(g) == selected]
    rows = archive.compare(slate, records, data.now_utc())
    summary = archive.summary(rows)
    if archive_ok:
        first, second, third = st.columns(3)
        first.metric('Winner accuracy', '—' if summary['accuracy'] is None else f"{summary['accuracy']:.1%}")
        second.metric('Score error / team', '—' if summary['score_mae'] is None else f"{summary['score_mae']:.1f} pts")
        third.metric('Total-points error', '—' if summary['total_mae'] is None else f"{summary['total_mae']:.1f} pts")
        st.caption(f"{summary['recorded_finals']} of {summary['finals']} completed games have eligible saved predictions · "
                   f"{summary['decisions']} decisive winner picks graded. Ties count for score errors, not winner accuracy.")
    table, detail = [], []
    for row in rows:
        game, saved = row['game'], row['saved']
        if not archive_ok and row['final_valid']:
            row['status'] = 'Prediction archive unavailable'
        prediction = saved['prediction'] if saved else None
        estimated = f"{prediction['first_score']:.1f} – {prediction['second_score']:.1f}" if prediction else '—'
        final = f"{int(game['away_score'])} – {int(game['home_score'])}" if row['final_valid'] else '—'
        pick = '—'
        if prediction:
            probability = prediction['first_probability']
            pick = saved['game']['away_team'] if probability > .5 else saved['game']['home_team'] if probability < .5 else 'No pick'
        table.append({'Matchup (away @ home)': f"{game['away_team']} @ {game['home_team']}",
            'Game recap': 'View game →' if row['final_valid'] else '',
            'Predicted score': estimated, 'Picked winner': pick, 'Final score': final,
            'Result': row['status'],
            'Score error / team': f"{row['score_error']:.1f}" if row['score_error'] is not None else '—',
            'Total error': f"{row['total_error']:.1f}" if row['total_error'] is not None else '—'})
        if saved:
            detail.append({'Matchup': f"{saved['game']['away_team']} @ {saved['game']['home_team']}",
                'Saved at': local_time(saved['saved_at'], zone), 'Saved kickoff': local_time(saved['game']['kickoff'], zone),
                'Model version': saved['model_version'], 'Weather coverage': saved['inputs']['weather_label']})
    st.dataframe(pd.DataFrame(table), hide_index=True, width='stretch', column_config={
        'Game recap': st.column_config.ButtonColumn('Game recap', width=120, type='tertiary',
            on_click=open_game, args=(rows, season, selected), key='results_open_game')})
    st.caption('Scores are away – home. Errors use the full saved values, before display rounding. Not recorded and schedule-changed games are excluded from accuracy.')
    if detail:
        with st.expander('Saved times & model versions'):
            st.dataframe(detail, hide_index=True, width='stretch')
            st.download_button('Download saved predictions', json.dumps(feed['document'], indent=2, allow_nan=False),
                file_name=f'nfl_default_predictions_{season}.json', mime='application/json')
    st.caption('Latest successful snapshot in the final 24 hours before kickoff; a two-minute save buffer protects the cutoff. The live matchup forecast may differ from an earlier archived forecast.')
    st.caption('Archive and final-score checks are cached for 15 minutes. GitHub schedules may be delayed or missed. This page makes no Odds API requests.')
    st.caption('Final-score feed retrieved: ' + local_time(source.get('fetched_at'), zone))
    if archive_ok and feed.get('fetched_at'):
        st.caption('Prediction archive retrieved: ' + local_time(feed['fetched_at'], zone))
