"""Start with bash start.command. Football calculations stay in model.py."""

from datetime import datetime
from html import escape
from pathlib import Path
import re
from zoneinfo import ZoneInfo, available_timezones

import pandas as pd
import streamlit as st

import assets
import carousel
import data
import forecast
import results_ui
import model
import prop_ui
import recap_ui
import schedule
import settings


st.set_page_config(page_title="NFL Game Predictor", page_icon="🏈", layout="wide")
st.html("<style>" + Path(__file__).with_name("styles.css").read_text() + "</style>")


@st.cache_data(ttl=900, max_entries=2, show_spinner=False)
def get_sources(season):
    return data.load_sources(season)


@st.cache_data(max_entries=8, show_spinner=False)
def get_evaluation(games, window):
    return model.evaluate(games, window)


@st.fragment(run_every=60)
def check_clock():
    if (data.now_utc() - st.session_state["page_checked"]).total_seconds() >= 60:
        st.rerun()
    st.caption("Schedule checked every minute · source snapshots cached for 15 minutes")


def finish_page():
    st.html('<div class="footer">NFL GAME PREDICTOR <span>Independent project · Current-season data</span></div>')
    check_clock()


def timestamp(value, zone):
    if not value:
        return "Not supplied"
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(zone).strftime("%b %d · %I:%M %p %Z")


def team_name(team):
    return data.text(teams.get(team, {}).get("team_name"), team)


def team_color(team):
    color = data.text(teams.get(team, {}).get("team_color"))
    return color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#52657d"


def logo_source(team):
    url = data.text(teams.get(team, {}).get("team_logo_espn"))
    return logo_images.get(url) or (assets.cached_image(url) if url else "") or ""


def logo(team):
    image = logo_source(team)
    if image:
        return f'<img class="team-logo" src="{image}" alt="{escape(team)} logo">'
    return f'<span class="team-monogram">{escape(team)}</span>'


def record(team):
    profile = model.team_profile(completed, {}, team)
    if not profile:
        return "0–0–0"
    return f"{profile['wins']}–{profile['losses']}–{profile['ties']}"


def form_html(profile):
    names = {"W": "Win", "L": "Loss", "T": "Tie"}
    badges = "".join(f'<span class="form-{item.lower()}" title="{names[item]}">{item}</span>' for item in profile["form"])
    return f'<div class="form-label">Last {len(profile["form"])} games</div><div class="form">{badges}</div>'


def choose_from_finder(key):
    # Keep the chosen game outside widget state: widgets disappear in Custom mode
    # and their old browser values must never replace a carousel selection.
    st.session_state["selected_game_id"] = st.session_state[key]


def swap_teams():
    first = st.session_state["custom_first"]
    st.session_state["custom_first"] = st.session_state["custom_second"]
    st.session_state["custom_second"] = first


def fixture_payload(game):
    away, home = game["away_team"], game["home_team"]
    state = schedule.game_state(game, data.now_utc())
    if state == "Final":
        state = f"Final · {away} {int(game['away_score'])} – {home} {int(game['home_score'])}"
    time = timestamp(game["kickoff"].isoformat(), display_zone) if game.get("kickoff") else "Time TBA"
    return {"id": game["game_id"], "away": away, "home": home,
            "away_color": team_color(away), "home_color": team_color(home),
            "away_logo": logo_source(away), "home_logo": logo_source(home),
            "away_record": record(away), "home_record": record(home),
            "kickoff": time, "status": state,
            "label": f"{team_name(away)} at {team_name(home)} · {time} · {state}"}


def show_scoreboard(away, home, profiles, prediction, config, game):
    first, second = profiles
    probability = prediction["first_probability"] * 100
    favored = away if probability >= 50 else home
    margin = abs(prediction["margin"])
    total = prediction["first_score"] + prediction["second_score"]
    tag = "WHAT-IF SCENARIO" if config["scenario"] or not game else "MATCHUP FORECAST"
    st.html(f'''<div class="scoreboard" style="--away:{team_color(away)};--home:{team_color(home)}">
        <div class="board-top"><span>{tag}</span><span>{escape(config['venue']['name'])}</span></div>
        <div class="score-grid"><div class="team-block">{logo(away)}<h2>{escape(team_name(away))}</h2>
        <div class="record">{record(away)} <span class="record-label">W–L–T</span></div>{form_html(first)}</div>
        <div class="score-center"><div class="scores"><strong>{prediction['first_score']:.1f}</strong><span>@</span><strong>{prediction['second_score']:.1f}</strong></div>
        <div class="score-sub">Expected points</div></div>
        <div class="team-block">{logo(home)}<h2>{escape(team_name(home))}</h2>
        <div class="record">{record(home)} <span class="record-label">W–L–T</span></div>{form_html(second)}</div></div>
        <div class="form-legend">Recent results: W = win · L = loss · T = tie · oldest → newest</div>
        <div class="score-summary"><span><small>PROJECTED MARGIN</small>{escape(favored)} by {margin:.1f}</span>
        <span><small>PROJECTED TOTAL</small>{total:.1f} points</span></div>
        <div class="prob-label"><span>{escape(away)} {probability:.1f}%</span><span>WIN CHANCE · DECISIVE RESULTS</span><span>{escape(home)} {100-probability:.1f}%</span></div>
        <div class="prob-bar"><div style="width:{probability:.3f}%"></div></div>
        <div class="board-foot">{escape(config['window_label'])} · {first['sample']} / {second['sample']} games used</div></div>''')
    st.caption("Expected scores are averages, so decimals are intentional. Win probabilities exclude ties. Model estimates are still being evaluated.")


def outcome_groups(bins, away, home):
    groups = [(f"{home} by 15+", lambda m: m <= -15),
              (f"{home} by 8–14", lambda m: -14 <= m <= -8),
              (f"{home} by 4–7", lambda m: -7 <= m <= -4),
              ("Within 3 points", lambda m: -3 <= m <= 3),
              (f"{away} by 4–7", lambda m: 4 <= m <= 7),
              (f"{away} by 8–14", lambda m: 8 <= m <= 14),
              (f"{away} by 15+", lambda m: m >= 15)]
    return [(label, sum(count for margin, count in bins.items() if includes(margin))) for label, includes in groups]


now = data.now_utc()
st.session_state["page_checked"] = now
season = data.current_season(now)
header, preferences = st.columns([6, 1], vertical_alignment="center")
with header:
    st.html(f'<div class="brand"><div><div class="eyebrow">NFL MATCHUPS / {season}</div>'
            '<h1>NFL Game Predictor<span class="blue-dot">.</span></h1>'
            '<p>Pick a matchup. Get the full picture.</p></div></div>')
with preferences:
    with st.popover("Preferences", icon=":material/settings:", width="stretch"):
        choice = st.selectbox("Kickoff time zone", ["Automatic (browser)"] + sorted(available_timezones()))
        detected = getattr(st.context, "timezone", None)
        zone_name = (detected or "UTC") if choice == "Automatic (browser)" else choice
        display_zone = ZoneInfo(zone_name)
        st.caption(zone_name if detected or choice != "Automatic (browser)" else "UTC · browser zone unavailable")
        st.caption("Data checks respect the shared 15-minute cache.")
        if st.button("Check updates", key="check_updates"):
            st.rerun()

initial_view = "Results" if st.query_params.get("view") == "results" else "Matchups"
view = st.segmented_control("View", ["Matchups", "Results"], default=initial_view,
    key="page_view", on_change=results_ui.change_view) or "Matchups"
if view == "Results":
    results_ui.render(season, display_zone)
    check_clock()
    st.stop()


try:
    with st.spinner("Getting the season's latest available data…"):
        sources = get_sources(season)
except RuntimeError as error:
    st.error(str(error))
    st.stop()

games = data.season_games(sources["games"]["rows"], season)
completed = data.completed_games(games, now)
teams = {data.team_code(row.get("team_abbr")): row for row in sources["teams"]["rows"]}
team_options = sorted({game[side] for game in games for side in ("home_team", "away_team")})
if len(team_options) < 2:
    st.info(f"The {season} season schedule has not been published yet.")
    st.stop()

latest = completed[-1]["gameday"] if completed else "No completed games"
st.html(f'<div class="data-strip"><span><i></i> {season} SEASON</span><span>Results through {escape(str(latest))}</span>'
        f'<span>Schedule retrieved {escape(timestamp(sources["games"].get("fetched_at"), display_zone))}</span></div>')
failed = [name for name, feed in sources.items() if feed.get("error")]
if failed:
    st.warning("Unavailable feeds: " + ", ".join(failed) + ". Missing values remain unavailable.")

week_options = ["Automatic"] + schedule.weeks_in_order(games)
week_column, mode_column = st.columns([2, 1], vertical_alignment="bottom")
with week_column:
    selected_week = st.selectbox("NFL week", week_options, key="slate_week",
        format_func=lambda key: "This week · automatic" if key == "Automatic" else schedule.week_label(key))
selected_week = schedule.current_week(games, now) if selected_week == "Automatic" else selected_week
slate = [game for game in games if schedule.week_key(game) == selected_week]
with mode_column:
    mode = st.segmented_control("Matchup", ["Scheduled games", "Custom matchup"], default="Scheduled games", key="matchup_mode") or "Scheduled games"

lookup = {game["game_id"]: game for game in slate}
ids = list(lookup)
if st.session_state.get("selected_game_id") not in ids and ids:
    available = [gid for gid in ids if not schedule.lock_reason(lookup[gid], now)]
    st.session_state["selected_game_id"] = available[0] if available else ids[0]

# Cache the slate's logos once so local scrolling can show every game immediately.
if mode == "Scheduled games" and ids:
    needed_teams = {game[side] for game in slate for side in ("away_team", "home_team")}
else:
    needed_teams = {st.session_state.get("custom_first", "BUF"), st.session_state.get("custom_second", "KC")}
urls = [data.text(teams.get(team, {}).get("team_logo_espn")) for team in needed_teams]
logo_images = assets.images(urls)
chosen = None
if mode == "Scheduled games" and slate:
    title_column, finder_column = st.columns([6, 1.3], vertical_alignment="center")
    with title_column:
        st.html(f'<div class="section-label">THIS WEEK <span>{escape(schedule.week_label(selected_week))} · {len(slate)} games</span></div>')
    with finder_column:
        with st.popover("Find a game", icon=":material/search:", width="stretch"):
            # A new committed game gets its own picker. The browser's previous
            # selectbox value must not overwrite a later carousel selection.
            finder_key = f'game_finder_{st.session_state["selected_game_id"]}'
            st.selectbox("Find a matchup", ids, index=ids.index(st.session_state["selected_game_id"]),
                key=finder_key, on_change=choose_from_finder, args=(finder_key,),
                format_func=lambda gid: f"{team_name(lookup[gid]['away_team'])} at {team_name(lookup[gid]['home_team'])} · {lookup[gid]['gameday']}")
    selected = st.session_state["selected_game_id"]
    carousel.render([fixture_payload(game) for game in slate], selected, f"carousel_{selected_week}")
    chosen = lookup[selected]
    away, home = chosen["away_team"], chosen["home_team"]
    context, week = chosen["game_id"], chosen["week"]
else:
    if mode == "Scheduled games":
        st.info("No games in this slate. Build a custom matchup below.")
    if st.session_state.get("custom_first") not in team_options:
        st.session_state["custom_first"] = "BUF" if "BUF" in team_options else team_options[0]
    if st.session_state.get("custom_second") not in team_options or st.session_state.get("custom_second") == st.session_state["custom_first"]:
        preferred = "KC" if st.session_state["custom_first"] != "KC" else "BUF"
        st.session_state["custom_second"] = preferred if preferred in team_options else next(team for team in team_options if team != st.session_state["custom_first"])
    left, swap, right = st.columns([3, 1, 3], vertical_alignment="bottom")
    with left:
        away = st.selectbox("Away team", team_options, key="custom_first", format_func=team_name)
    if st.session_state["custom_second"] == away:
        st.session_state["custom_second"] = next(team for team in team_options if team != away)
    with swap:
        st.button("Swap ⇄", key="swap_teams", on_click=swap_teams, width="stretch")
    with right:
        home = st.selectbox("Home team", [team for team in team_options if team != away], key="custom_second", format_func=team_name)
    context, week = f"custom_{away}_{home}", selected_week[2]
    logo_images.update(assets.images([data.text(teams.get(team, {}).get("team_logo_espn")) for team in (away, home)]))
    st.caption("Unscheduled what-if matchup · real sportsbook lines are available for official games only")

if chosen and schedule.confirmed_final(chosen, data.now_utc()):
    # Keep the carousel above the recap. No navigation, pregame controls or odds calls.
    recap_ui.render(chosen, display_zone)
    finish_page()
    st.stop()

st.html(f'<style>.stApp {{ --selected-away:{team_color(away)}; --selected-home:{team_color(home)}; }}</style>')
config = settings.render(chosen, games, sources, away, home, season, week, context)
window = config["window"]
evaluation = get_evaluation(completed, window)
profiles = [model.team_profile(completed, model.stats_index(sources["stats"]["rows"]), team, window) for team in (away, home)]
prediction = None
locked = schedule.lock_reason(chosen, data.now_utc()) if chosen else None

if locked:
    st.info(locked)
    saved = st.session_state.get("pregame_snapshots", {}).get(chosen["game_id"])
    if saved:
        p = saved["prediction"]
        st.write(f"Session simulation: **{saved['away']} {p['first_score']:.1f} · {saved['home']} {p['second_score']:.1f}**")
        st.caption("Saved " + timestamp(saved["saved_at"], display_zone) + ". The Results view tracks archived default predictions separately.")
elif any(profile is None for profile in profiles):
    st.info("Both teams need completed games this season before this model can estimate the matchup.")
else:
    prediction = forecast.calculate(profiles, config, evaluation["margin_sd"])
    show_scoreboard(away, home, profiles, prediction, config, chosen)
    reports = [data.report_for_team(sources["injuries"]["rows"], team, season, week) for team in (away, home)]
    injuries_label = f"{len(config['unavailable'])} unavailable" if all(reports) else "Report coverage incomplete"
    st.html(f'<div class="conditions-strip"><span><b>CONDITIONS</b>{escape(config["weather_label"])}</span>'
            f'<span><b>AVAILABILITY</b>{escape(injuries_label)}</span>'
            f'<span><b>FORM</b>{escape(config["window_label"])}</span></div>')
    if config["unavailable"]:
        st.caption("Reported availability is loaded. Replacement quality and teammate role changes are not measured; extra point assumptions are optional in Advanced settings.")
    stats_column, reasons_column = st.columns(2, gap="medium")
    with stats_column:
        with st.container(border=True):
            st.markdown("#### Projected team stats")
            table = {"Stat": ["Passing yards", "Rushing yards", "Turnovers"]}
            for index, team in enumerate((away, home)):
                values = prediction["projections"][index]
                table[team] = ["—" if values[field] is None else f"{values[field]:.1f}" for field in ("passing", "rushing", "turnovers")]
            st.dataframe(pd.DataFrame(table).set_index("Stat"), width="stretch")
            st.caption("Opponent-adjusted estimates · detailed stats need separate validation")
    with reasons_column:
        with st.container(border=True):
            st.markdown("#### Why this estimate?")
            for team, profile in zip((away, home), profiles):
                st.write(f"**{team}:** {profile['scored']:.1f} scored · {profile['allowed']:.1f} conceded per game")
            st.caption(f"{config['home_choice']} · assumed 2-point home advantage in the margin; zero at a neutral site")
            if config["forecast"]:
                st.caption("Kickoff forecast: " + timestamp(config["forecast"]["forecast_hour"], display_zone))
            st.caption("Weather adjustments are initial assumptions; the base-model backtest does not validate them.")

# Player Lines stay visible; paid lines load only on an explicit button click.
if chosen:
    with st.container(key="player_lines_section", border=True):
        st.markdown("#### Player Lines")
        prop_ui.render(chosen, season, sources, teams, completed, config["conditions"], config["unavailable"],
                       prediction, evaluation, display_zone)

with st.expander("How close could this game be?", key="outcomes", on_change="rerun") as outcomes:
    if outcomes.open:
        st.caption("Simulate possible winning margins. The middle group means a close game, not a predicted NFL tie.")
        locked_now = schedule.lock_reason(chosen, data.now_utc()) if chosen else None
        run = st.button("Show possible margins", key="run_simulation", type="primary", disabled=bool(locked_now or not prediction))
        sample_key = str((context, config, prediction))
        if run and prediction:
            bins = model.simulate(prediction)
            saved_at = data.now_utc()
            if chosen and schedule.lock_reason(chosen, saved_at):
                st.info("Kickoff has arrived. This simulation was not saved.")
            else:
                st.session_state["simulation"] = {"key": sample_key, "bins": bins}
                if chosen:
                    st.session_state.setdefault("pregame_snapshots", {})[chosen["game_id"]] = {
                        "saved_at": saved_at.isoformat(), "away": away, "home": home,
                        "prediction": prediction, "conditions": config["conditions"].copy()}
        simulation = st.session_state.get("simulation", {})
        if simulation.get("key") == sample_key:
            bins = simulation["bins"]
            groups = outcome_groups(bins, away, home)
            st.html(f'<div class="outcome-teams"><span>{logo(home)}{escape(team_name(home))}</span>'
                    f'<span>{logo(away)}{escape(team_name(away))}</span></div>')
            maximum = max(count for _, count in groups) or 1
            bars = []
            for index, (label, count) in enumerate(groups):
                color = team_color(home) if index < 3 else team_color(away) if index > 3 else "#73839c"
                bars.append(f'<div class="outcome-row"><span>{escape(label)}</span><div><i style="width:{count/maximum*100:.2f}%;background:{color}"></i></div><b>{count/10000:.1%}</b></div>')
            st.html('<div class="outcome-chart">' + "".join(bars) + '</div>')
            st.caption("Share of 10,000 model-simulated games · more simulations reduce sampling noise, not model error")

with st.expander("Development backtest", key="model_results", on_change="rerun") as results:
    if results.open:
        st.write(f"{season} regular season · {config['window_label']} · each game predicted from earlier weeks only")
        if evaluation["games"]:
            a, b, c, d = st.columns(4)
            a.metric("Winner accuracy", f"{evaluation['accuracy']:.1%}")
            b.metric("Always pick home", f"{evaluation['home_accuracy']:.1%}")
            c.metric("Score error / team", f"{evaluation['score_mae']:.1f} pts")
            d.metric("Games evaluated", evaluation["games"])
            st.caption(f"Brier score {evaluation['brier']:.3f} · lower is better · ties excluded from winner metrics")
        else:
            st.info("Not enough completed games to evaluate the season yet.")
        st.write("Development backtest of the base score model. These are not untouched future results. Injury/weather changes and player projections need separate validation.")

with st.expander("Data sources & freshness"):
    st.dataframe([{"Feed": name.title(), "Source updated": timestamp(feed.get("updated_at"), display_zone),
        "Retrieved": timestamp(feed.get("fetched_at"), display_zone), "Status": "Unavailable" if feed.get("error") else "Available"}
        for name, feed in sources.items()], hide_index=True, width="stretch")
    st.markdown("[NFL data: nflverse](https://github.com/nflverse/nflverse-data) · [Stadiums: greerreNFL](https://github.com/greerreNFL/Stadiums) · [Forecasts: Open-Meteo](https://open-meteo.com/)")
    st.caption("Retrieval time is not the source's update time. Snapshots are not a live play-by-play feed. Team names and marks belong to their owners.")
finish_page()
