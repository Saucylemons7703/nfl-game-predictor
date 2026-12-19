"""Contextual player lines: one model lean per card, with no personal pick controls."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html import escape

import streamlit as st

import assets
import data
import odds
import player_model
import schedule


CACHE_SECONDS = 900
MAX_QUOTE_AGE = timedelta(minutes=30)
PAGE_SIZE = 6
WEEKLY_COLUMNS = ['player_id', 'season', 'season_type', 'week', 'game_id', 'team',
                  'attempts', 'targets', 'carries', 'passing_yards', 'passing_tds',
                  'rushing_yards', 'receiving_yards', 'receptions']


def configured_key():
    key = odds.read_key()
    if key:
        return key
    try:
        return str(st.secrets.get('ODDS_API_KEY', '')).strip()
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return ''


@st.cache_data(ttl=60, max_entries=2, show_spinner=False)
def get_events(api_key):
    return odds.request('/events', {}, api_key)


@st.cache_data(ttl=CACHE_SECONDS, max_entries=256, show_spinner=False)
def get_lines(event_id, market, book, api_key):
    return odds.request(f'/events/{event_id}/odds',
        {'markets': market, 'bookmakers': book, 'oddsFormat': 'decimal', 'includeSids': 'true'}, api_key)


@st.cache_data(ttl=900, max_entries=2, show_spinner=False)
def get_weekly_players(season):
    return data.fetch_optional(f'{data.RELEASE}/stats_player/stats_player_week_{season}.csv', WEEKLY_COLUMNS)


@st.cache_data(ttl=900, max_entries=2, show_spinner=False)
def get_defensive_snaps(season):
    columns = ['game_id', 'team', 'pfr_player_id', 'position', 'defense_pct']
    return data.fetch_optional(f'{data.RELEASE}/snap_counts/snap_counts_{season}.csv', columns)


def source_time(value, zone):
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(zone).strftime('%b %d · %I:%M %p %Z')
    except (ValueError, AttributeError):
        return 'Update time unavailable'


def is_stale(quote, fetched_at, now):
    try:
        updated = datetime.fromisoformat(quote['updated_at'].replace('Z', '+00:00'))
        fetched = datetime.fromisoformat(fetched_at)
        return now - updated > MAX_QUOTE_AGE or (now - fetched).total_seconds() >= CACHE_SECONDS
    except (KeyError, TypeError, ValueError):
        return True


def load_response(game, market, book, teams, key):
    if schedule.lock_reason(game, data.now_utc()):
        return {'error': 'Kickoff has arrived. Pregame lines are locked.'}
    events = get_events(key)
    if events.get('error'):
        return events
    event = odds.match_event(events.get('data', []), game, teams)
    if not event:
        return {'error': 'No unique provider event matches the teams and kickoff. Lines may not be open, or the schedule may have changed.'}
    # Recheck after the event lookup, before spending any market credits.
    if schedule.lock_reason(game, data.now_utc()):
        return {'error': 'Kickoff has arrived. Pregame lines are locked.'}
    return get_lines(event['id'], market, book, key)


def card_html(quote, person, projection, game, fetched_at, zone, category, headshot=''):
    stale = is_stale(quote, fetched_at, data.now_utc())
    locked = schedule.lock_reason(game, data.now_utc())
    comparison = player_model.compare(projection, quote['line']) if not projection.get('error') else None
    lean = comparison['lean'] if comparison and not stale and not locked else 'No clear edge'
    label = lean.upper() if lean in ('Over', 'Under') else 'NO LEAN'
    style = lean.lower() if lean in ('Over', 'Under') else 'no-lean'
    initials = ''.join(word[0] for word in quote['player'].split()[:2]).upper()
    if headshot.startswith('data:image/'):
        photo = f'<img class="player-headshot" src="{headshot}" alt="{escape(quote["player"])} portrait">'
    else:
        photo = f'<div class="portrait-fallback" aria-label="Player photo unavailable">{escape(initials)}</div>'
    metadata = data.text(person.get('team')) + ' · ' + data.text(person.get('position')) if person else 'GAME TOTAL'
    estimate = '—' if projection.get('error') else f'{projection["expected"]:.1f}'
    workload = ''
    if not locked and not stale and not projection.get('error') and projection.get('workload_note'):
        boost = projection['workload_factor'] - 1
        workload = (f'<div class="workload-note"><b>Workload +{boost:.0%} · assumed</b>'
                    f'<span>{escape(projection["workload_note"])}</span></div>')
    injury = projection.get('defensive_injury', {})
    if not locked and not stale and not projection.get('error') and injury.get('note'):
        workload += (f'<div class="workload-note"><b>Defensive absence +{injury["factor"]-1:.0%} · assumed</b>'
                     f'<span>{escape(injury["note"])}</span></div>')
    chance = ''
    if locked:
        reason = 'Pregame analysis is locked at kickoff.'
    elif stale:
        reason = 'This quote needs an update before a current lean is available.'
    elif projection.get('error'):
        reason = projection['error'].replace('No clear edge.', '').replace('no clear edge.', '').strip()
    elif not comparison:
        reason = 'Recent results do not provide enough variation for a useful probability.'
    elif lean not in ('Over', 'Under'):
        reason = 'The model is too close to the line for a clear call.'
    else:
        probability = comparison['probabilities'][lean]
        chance = f'<span class="lean-chance">{probability:.0%}<small>estimated chance</small></span>'
        direction = 'above' if projection['expected'] > quote['line'] else 'below'
        reason = f'Model estimate is {abs(projection["expected"] - quote["line"]):.1f} {direction} the line after available matchup adjustments.'
    return f'''<article class="player-card {style}">
        <div class="player-identity">{photo}<div><span class="prop-team">{escape(metadata)}</span><h3>{escape(quote['player'])}</h3>
        <span class="prop-opponent">{escape(game['away_team'])} @ {escape(game['home_team'])}</span></div></div>
        <div class="prop-stat">{escape(category)}</div>
        <div class="line-comparison"><div><small>BOOK LINE</small><strong>{quote['line']:g}</strong></div>
        <div><small>MODEL ESTIMATE</small><b>{estimate}</b></div></div>
        <div class="model-lean"><span class="lean-direction">{label}</span>{chance}</div>
        <p class="lean-reason">{escape(reason)}</p>
        {workload}
        <div class="quote-source">{escape(quote['book'])} · {escape(source_time(quote.get('updated_at'), zone))}</div>
        </article>'''


def season_usage(person, aggregates):
    if not person:
        return 0
    row = next((row for row in aggregates if row.get('player_id') == person.get('gsis_id')), {})
    return sum(model_number(row, name) for name in ('attempts', 'targets', 'carries'))


def model_number(row, name):
    value = row.get(name)
    try:
        return float(value) if value is not None and data.text(value) else 0.0
    except (ValueError, TypeError):
        return 0.0


def show_credits(zone, usage_error=False):
    status = odds.credit_status(odds.quota_snapshot(), data.now_utc().astimezone(zone))
    site = '—' if status['site_remaining'] is None else f"{status['site_remaining']:,}"
    api = '—' if status['api_remaining'] is None else f"{status['api_remaining']:,}"
    reset = status['reset_date']
    reset_label = f"{reset:%B} {reset.day}, {reset.year}"
    days = 'Reset day today' if status['reset_days'] == 0 else f"About {status['reset_days']} days"
    st.html(f'<div class="credit-strip" aria-label="Shared odds credits">'
        f'<div><small>SHARED SITE CREDITS AVAILABLE</small><strong>{site}</strong><span>{odds.monthly_credit_limit():,} monthly usage ceiling</span></div>'
        f'<div><small>API CREDITS REMAINING</small><strong>{api}</strong><span>Shared across all visitors</span></div>'
        f'<div><small>MONTHLY RESET DATE</small><b>{reset_label}</b><span>{days} · timing approximate</span></div></div>')
    if status['checked_at']:
        st.caption('Last usage check: ' + source_time(status['checked_at'], zone) +
                   '. Provider resets on the 1st; an exact reset time is not supplied.')
    else:
        st.caption('Current credit balance is unavailable. No balance is assumed; the monthly reset is on the 1st.')
    if usage_error:
        st.caption('The free usage check could not complete. Any displayed balance is the last verified snapshot.')


def render(game, season, sources, teams, completed, conditions, unavailable,
           team_prediction, evaluation, zone):
    key = configured_key()
    # Free event discovery also reports usage; share it for 60 seconds across viewers.
    usage = get_events(key) if key else None
    credit_panel = st.empty()
    locked = schedule.lock_reason(game, data.now_utc())
    if locked:
        with credit_panel.container():
            show_credits(zone, bool(usage and usage.get('error')))
        st.info(locked)
        return
    preferences = st.session_state.setdefault('line_preferences', {'category': 'Passing yards', 'book': 'DraftKings'})
    context_column, source_column = st.columns([4, 2], vertical_alignment='bottom')
    with context_column:
        st.markdown(f"**{game['away_team']} @ {game['home_team']}**")
        st.caption(source_time(game['kickoff'].isoformat(), zone))
    with source_column:
        book_name = st.selectbox('Line source', list(odds.BOOKS), index=list(odds.BOOKS).index(preferences['book']), key='prop_book')
    category = st.pills('Stat category', list(odds.MARKETS), default=preferences['category'], key='prop_category') or preferences['category']
    preferences.update(category=category, book=book_name)
    market, field, kind = odds.MARKETS[category]
    book = odds.BOOKS[book_name]
    request_id = (game['game_id'], market, book)
    boards = st.session_state.setdefault('line_boards', {})
    if st.session_state.get('line_selection') != request_id:
        st.session_state['line_selection'] = request_id
        st.session_state['approved_line_request'] = None
    st.warning('Loading fresh lines may use 1 shared API credit. Cached lines use 0 additional credits. Credits are shared by all visitors.')
    load = st.button('Load player predictions', key='load_predictions', type='primary', disabled=not key)
    if load:
        st.session_state['approved_line_request'] = request_id
        with st.spinner('Checking this category…'):
            boards[request_id] = load_response(game, market, book, teams, key)
    # Render after the click so the counter includes the just-completed request.
    with credit_panel.container():
        show_credits(zone, bool(usage and usage.get('error')))
    if not key:
        st.info("The site's odds feed is not connected. Live lines are unavailable.")
        return
    if st.session_state.get('approved_line_request') != request_id:
        st.caption('Choose a game, category and source, then click Load player predictions. No player lines load automatically.')
        return
    response = boards.get(request_id)
    if not response:
        return
    if response.get('error'):
        st.info(response['error'])
        return
    event = response.get('data', {})
    if not odds.match_event([event], game, teams):
        st.warning('Kickoff no longer matches the schedule. Current line analysis is unavailable.')
        return
    quotes = odds.quotes_from_event(event, market, book)
    if not quotes:
        st.info('No lines in this category from this source yet. Try another category or source.')
        return
    people = [(quote, player_model.find_player(quote['player'], sources['rosters']['rows'],
        (game['away_team'], game['home_team']), season)) for quote in quotes]
    people.sort(key=lambda item: (-season_usage(item[1], sources['players']['rows']), item[0]['player']))
    page_key = 'players_shown_' + '|'.join(request_id)
    visible = st.session_state.get(page_key, PAGE_SIZE)
    if visible < len(people) and st.button('Show more players', key='more_players'):
        visible += PAGE_SIZE
        st.session_state[page_key] = visible
    people = people[:visible]
    # Portraits download together while the main thread loads the stat feed.
    with st.spinner('Loading player analysis…'):
        with ThreadPoolExecutor(max_workers=1) as pool:
            photos_task = pool.submit(assets.portraits, [person for _, person in people if person])
            weekly = get_weekly_players(season) if field else None
            snap_feed = get_defensive_snaps(season) if field in ('receiving_yards', 'rushing_yards') and unavailable else None
            prepared = []
            for quote, person in people:
                projection = {'error': 'Player identity or current-season stats could not be verified.'}
                if market == 'totals':
                    projection = {'error': 'Not enough earlier score errors to estimate this total.'}
                    if team_prediction and evaluation.get('total_sd'):
                        projection = {'expected': team_prediction['first_score'] + team_prediction['second_score'],
                            'spread': evaluation['total_sd'], 'kind': 'score', 'sample': evaluation['total_samples'], 'error': None}
                elif person and weekly and not weekly.get('error'):
                    opponent = game['home_team'] if data.team_code(person.get('team')) == game['away_team'] else game['away_team']
                    projection = player_model.projection(person, field, kind, weekly['rows'], completed,
                        sources['stats']['rows'], opponent, conditions, unavailable, sources['rosters']['rows'],
                        snap_feed['rows'] if snap_feed and not snap_feed.get('error') else [])
                prepared.append((quote, person, projection))
            photos = photos_task.result()
    # A slow feed cannot make a forecast appear after its kickoff deadline.
    locked = schedule.lock_reason(game, data.now_utc())
    if locked:
        st.info(locked)
        return
    cards = []
    for quote, person, projection in prepared:
        portrait = photos.get(data.text(person.get('gsis_id')), '') if person else ''
        cards.append(card_html(quote, person, projection, game, response['fetched_at'], zone, category, portrait))
    st.html('<div class="player-grid">' + ''.join(cards) + '</div>')
    st.caption(f'{len(people)} of {len(quotes)} lines · ordered by season involvement · retrieved {source_time(response["fetched_at"], zone)}')
    with st.popover('Data & model notes', icon=':material/info:'):
        st.write('Model leans are experimental. At least five recent appearances are needed. Yardage uses recent variability; count stats use a Poisson assumption. A lean needs at least 55% of non-push model outcomes on one side.')
        st.write('Weather affects passing and receiving yards. A player marked unavailable receives no lean. A recent primary quarterback being unavailable also blocks player projections. Replacement quality is not modeled.')
        st.write('Workload assumptions: one of the top two target earners out adds up to 10% to remaining receiving yards/receptions. A leading RB out adds up to 25% to the next available RB by carries. Roles use those same baseline games. Each boost is scaled by the fraction of baseline games in which the missing teammate had targets/carries; already-reflected absences get no extra boost. Receiving boosts do not stack; the overall workload cap is 25%. These percentages are editable assumptions, not measured injury effects.')
        st.write('Defensive absence assumptions: a reported unavailable regular CB adds up to 5% to receiving yards; a regular DT/NT adds up to 5% to rushing yards. Regular means at least 50% of defensive snaps in three opponent baseline games. Each rule applies once and scales by regular participation in that same opponent window. Starter status is inferred; missing identity or snap coverage receives no extra boost. These are not fitted injury effects.')
        st.write('Full-game estimates use final stats including overtime. Integer-line pushes are kept separate. This app does not settle wagers; participation, void and push rules depend on the book. PrizePicks prices are indicative.')
        quota = odds.quota_snapshot()
        if quota:
            st.write(f"Odds credits: {quota.get('remaining', '—')} remaining / {quota.get('used', '—')} used. Last provider request cost {quota.get('last', '—')}.")
        st.caption(f"Site credit ceiling: {odds.monthly_credit_limit()} provider-reported credits used this month. Shared across visitors; only the site owner can configure this limit.")
        st.caption('Only clicking Load player predictions can request paid odds. Changing game/category/source requires another click. Free usage checks share a 60-second cache; identical line requests share a 15-minute cache. Clock checks never reload paid lines.')
        if weekly:
            st.caption(f"nflverse player stats · {season} · source updated {source_time(weekly.get('updated_at'), zone)} · retrieved {source_time(weekly.get('fetched_at'), zone)}")
        if snap_feed:
            st.caption(f"nflverse/PFR defensive snaps · {season} · source updated {source_time(snap_feed.get('updated_at'), zone)} · retrieved {source_time(snap_feed.get('fetched_at'), zone)}")
            if snap_feed.get('error'):
                st.write('Defensive snap feed unavailable. Extra defensive injury boosts are skipped.')
        for quote, person, projection in prepared:
            st.write(f"**{quote['player']}** · {quote['book']} · {quote['market']} · line {quote['line']:g}")
            if projection.get('recent'):
                st.caption('Recent appearances: ' + ', '.join(f'{value:g}' for value in projection['recent']))
            if projection.get('defensive_injury'):
                st.caption(projection['defensive_injury']['status'])
            if not projection.get('error'):
                comparison = player_model.compare(projection, quote['line'])
                if comparison:
                    values = comparison['probabilities']
                    st.caption(f"Over {values['Over']:.1%} · Under {values['Under']:.1%} · Push {values['Push']:.1%}")
            if book != 'prizepicks':
                st.caption('Decimal prices: ' + ' / '.join(f'{side} {quote["prices"].get(side, "—")}' for side in ('Over', 'Under')))
