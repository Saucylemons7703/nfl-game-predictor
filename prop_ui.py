"""Player-line cards. Data access and player math live in separate modules."""

from datetime import datetime, timedelta
from hashlib import sha256
from html import escape

import streamlit as st

import data
import odds
import player_model
import schedule


CACHE_SECONDS = 900
MAX_QUOTE_AGE = timedelta(minutes=30)


def configured_key():
    key = odds.read_key()
    if key:
        return key
    try:
        return str(st.secrets.get("ODDS_API_KEY", "")).strip()
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return ""


@st.cache_data(ttl=3600, max_entries=2, show_spinner=False)
def get_events(api_key):
    return odds.request("/events", {}, api_key)


@st.cache_data(ttl=CACHE_SECONDS, max_entries=128, show_spinner=False)
def get_lines(event_id, market, book, api_key):
    return odds.request(f"/events/{event_id}/odds",
        {"markets": market, "bookmakers": book, "oddsFormat": "decimal", "includeSids": "true"}, api_key)


@st.cache_data(ttl=900, max_entries=2, show_spinner=False)
def get_weekly_players(season):
    return data.fetch_optional(f"{data.RELEASE}/stats_player/stats_player_week_{season}.csv")


@st.cache_data(ttl=86400, max_entries=256, show_spinner=False)
def get_headshot(url):
    return data.fetch_logo(url)


def source_time(value, zone):
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(zone).strftime("%b %d · %I:%M %p %Z")
    except (ValueError, AttributeError):
        return "Update time unavailable"


def is_stale(quote, fetched_at, now):
    try:
        updated = datetime.fromisoformat(quote["updated_at"].replace("Z", "+00:00"))
        fetched = datetime.fromisoformat(fetched_at)
        return now - updated > MAX_QUOTE_AGE or (now - fetched).total_seconds() >= CACHE_SECONDS
    except (KeyError, TypeError, ValueError):
        return True


def display_card(quote, person, projection, game, fetched_at, zone, scenario):
    identity = "|".join(str(quote[key]) for key in ("event_id", "book_key", "market", "player", "line"))
    card_id = sha256(identity.encode()).hexdigest()[:20]
    stale = is_stale(quote, fetched_at, data.now_utc())
    locked = schedule.lock_reason(game, data.now_utc())
    comparison = player_model.compare(projection, quote["line"]) if not projection.get("error") else None
    lean = comparison["lean"] if comparison and not stale and not locked else "No clear edge"
    badge_class = "edge" if lean != "No clear edge" else "no-edge"
    image = ""
    if person:
        url = data.text(person.get("headshot_url"))
        headshot = get_headshot(url) if url else ""
        if headshot:
            image = f'<img class="player-headshot" src="{headshot}" alt="{escape(quote["player"])}">'
    with st.container(border=True, key=f"prop_{card_id}"):
        st.html(f'<div class="prop-card">{image}<span class="prop-team">'
            f'{escape(data.text(person.get("team")) + " · " + data.text(person.get("position"))) if person else "GAME"}'
            f'</span><h3>{escape(quote["player"])}</h3>'
            f'<span class="prop-opponent">{escape(game["away_team"])} @ {escape(game["home_team"])}</span>'
            f'<strong class="prop-line">{quote["line"]:g}</strong>'
            f'<span class="lean-badge {badge_class}">{escape(lean)}</span></div>')
        if projection.get("error"):
            st.caption(projection["error"])
        else:
            st.caption(f"Scenario estimate {projection['expected']:.1f} · {projection['sample']} earlier games")
            if "recent" in projection:
                with st.expander("Why this estimate?"):
                    st.write("Recent appearances: " + ", ".join(f"{value:g}" for value in projection["recent"]))
                    st.caption(f"Opponent allowance factor ×{projection['defense_factor']:.2f} · weather factor ×{projection['weather_factor']:.2f}")
            if comparison and not stale and not locked:
                chances = comparison["probabilities"]
                st.caption(f"Over {chances['Over']:.0%} · Under {chances['Under']:.0%} · Push {chances['Push']:.1%}")
                prices = quote["prices"]
                if quote["book_key"] != "prizepicks" and all(isinstance(prices.get(s), (int, float)) and prices[s] > 1 for s in ("Over", "Under")):
                    book_over = (1 / prices["Over"]) / (1 / prices["Over"] + 1 / prices["Under"])
                    decisive = chances["Over"] + chances["Under"]
                    if decisive:
                        difference = chances["Over"] / decisive - book_over
                        st.caption(f"Over probability vs no-vig book: {difference:+.1%} pts · unvalidated model")
        if stale:
            st.caption("Stale or unconfirmed quote time · load lines to check for an update")
        if locked:
            st.caption(locked)
        st.caption(f"{quote['book']} · updated {source_time(quote.get('updated_at'), zone)}")
        if quote["book_key"] != "prizepicks":
            st.caption("Decimal prices · " + " / ".join(f"{side} {quote['prices'].get(side, '—')}" for side in ("Over", "Under")))
        choice = st.segmented_control("Your lean", ["Less", "More"], key=f"lean_{card_id}",
            disabled=bool(stale or locked or projection.get("error")), width="stretch")
        if choice:
            # A changed client widget cannot bypass the server's kickoff/age checks.
            saved_at = data.now_utc()
            if not schedule.lock_reason(game, saved_at) and not is_stale(quote, fetched_at, saved_at) and not projection.get("error"):
                picks = st.session_state.setdefault("saved_prop_picks", {})
                if picks.get(card_id, {}).get("selection") != choice:
                    picks[card_id] = {"selection": choice, "quote": quote.copy(), "schedule_id": game["game_id"],
                        "gsis_id": person.get("gsis_id") if person else None,
                        "projection": projection.copy(), "scenario": scenario,
                        "saved_at": saved_at.isoformat()}


def render(game, season, sources, teams, completed, conditions, unavailable,
           team_prediction, evaluation, zone):
    st.subheader("Player Lines")
    st.caption("Real book lines. Inspectable estimates. Your game-day scenario.")
    controls = st.columns([2, 1])
    with controls[0]:
        category = st.segmented_control("Stat category", list(odds.MARKETS), default="Passing yards", key="prop_category")
    with controls[1]:
        book_name = st.selectbox("Line source", list(odds.BOOKS), key="prop_book")
    if not game:
        st.info("Choose an official scheduled game in Matchup Lab to see its real lines. Custom matchups have no sportsbook event.")
        return
    st.write(f"**{game['away_team']} @ {game['home_team']}** · {source_time(game['kickoff'].isoformat(), zone) if game.get('kickoff') else 'Time TBA'}")
    key = configured_key()
    locked = schedule.lock_reason(game, data.now_utc())
    if not key:
        st.info("Live player lines are unavailable until this site's odds feed is connected. No sample lines are shown.")
    if locked:
        st.info(locked)
        for pick in st.session_state.get("saved_prop_picks", {}).values():
            if pick.get("schedule_id") == game["game_id"]:
                quote = pick["quote"]
                st.write(f"Saved: **{quote['player']} · {pick['selection']} {quote['line']:g}** · {quote['book']}")
        return
    market, field, kind = odds.MARKETS[category or "Passing yards"]
    book = odds.BOOKS[book_name]
    request_id = (game["game_id"], market, book)
    clicked = st.button("Load lines · up to 1 credit", key="load_lines", type="primary", disabled=not key or bool(locked))
    st.caption("Loads this game and category only · shared 15-minute cache · changing conditions uses no odds credits")
    if clicked and not schedule.lock_reason(game, data.now_utc()):
        with st.spinner("Checking the selected game's lines…"):
            events = get_events(key)
            if events.get("error"):
                st.warning(events["error"])
            else:
                event = odds.match_event(events.get("data", []), game, teams)
                if not event:
                    st.info("No unique provider event matches both teams and kickoff. Lines may not be open, or the schedule may have changed.")
                else:
                    response = get_lines(event["id"], market, book, key)
                    st.session_state.setdefault("line_boards", {})[request_id] = response
    quota = odds.quota_snapshot()
    if quota:
        st.caption(f"Odds credits · {quota.get('remaining', '—')} remaining · {quota.get('used', '—')} used · last API request cost {quota.get('last', '—')}")
    response = st.session_state.get("line_boards", {}).get(request_id)
    if not response:
        return
    if response.get("error"):
        st.warning(response["error"])
        return
    event = response.get("data", {})
    if not odds.match_event([event], game, teams):
        st.warning("The provider's kickoff no longer matches the schedule. No picks are enabled.")
        return
    quotes = odds.quotes_from_event(event, market, book)
    if not quotes:
        st.info("This bookmaker has no available lines in this category for this game. Other books or categories may differ.")
        return
    weekly = get_weekly_players(season) if field else None
    if weekly:
        st.caption(f"nflverse player stats · {season} season · source updated {source_time(weekly.get('updated_at'), zone)} · fetched {source_time(weekly.get('fetched_at'), zone)}")
    prepared = []
    for quote in quotes:
        person = None
        if market == "totals":
            projection = {"error": "Not enough prior score errors to estimate a total."}
            if team_prediction and evaluation.get("total_sd"):
                projection = {"expected": team_prediction["first_score"] + team_prediction["second_score"],
                    "spread": evaluation["total_sd"], "kind": "score", "sample": evaluation["total_samples"], "error": None}
        else:
            person = player_model.find_player(quote["player"], sources["rosters"]["rows"],
                (game["away_team"], game["home_team"]), season)
            projection = {"error": "Player identity or current-season data could not be verified. No clear edge."}
            if person and weekly and not weekly.get("error"):
                opponent = game["home_team"] if data.team_code(person.get("team")) == game["away_team"] else game["away_team"]
                projection = player_model.projection(person, field, kind, weekly["rows"], completed,
                    sources["stats"]["rows"], opponent, conditions, unavailable)
        prepared.append((quote, person, projection))
    prepared.sort(key=lambda item: (-item[2].get("usage", 0), item[0]["player"]))
    st.caption("Featured by recent pass attempts, targets and carries; popularity data are not provided. Lines fetched " + source_time(response["fetched_at"], zone))
    for start in range(0, len(prepared), 3):
        columns = st.columns(3)
        for column, (quote, person, projection) in zip(columns, prepared[start:start + 3]):
            with column:
                display_card(quote, person, projection, game, response["fetched_at"], zone,
                    {"weather": conditions.copy(), "unavailable_ids": sorted(unavailable)})
    st.caption("These are unvalidated model leans, not measured betting edges. Yards use recent variability; counts use a Poisson assumption. Five appearances are a small sample.")
    st.caption("Weather affects passing/receiving yards only. A selected player's absence blocks their projection. Replacement-QB effects and teammate target redistribution are not modeled; team lineup point adjustments are not reused as player effects.")
    st.caption("Full-game estimates use final stats, including overtime. Whole-number pushes are shown separately. This app does not settle picks or model participation/void rules. Check the selected book's rules. PrizePicks prices are indicative and are not used to calculate betting value.")
    st.caption("Personal leans are saved only in this browser session and lock at kickoff. No wagers are placed.")
