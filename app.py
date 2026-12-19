"""Run with: python -m streamlit run app.py"""

from datetime import datetime
from html import escape
from pathlib import Path
import re
from zoneinfo import ZoneInfo, available_timezones

import pandas as pd
import streamlit as st

import data
import model
import prop_ui
import schedule


st.set_page_config(page_title="NFL Game Predictor", page_icon="🏈", layout="wide")
st.html("<style>" + Path(__file__).with_name("styles.css").read_text() + "</style>")


@st.cache_data(ttl=900, max_entries=2, show_spinner=False)
def get_sources(season):
    return data.load_sources(season)


@st.cache_data(ttl=1800, max_entries=64, show_spinner=False)
def get_forecast(stadium, game_time):
    return data.forecast_for_game(stadium, game_time)


@st.cache_data(max_entries=8, show_spinner=False)
def get_evaluation(games, window):
    return model.evaluate(games, window)


@st.cache_data(ttl=86400, max_entries=4, show_spinner=False)
def get_logos(urls):
    return data.load_logos(urls)


@st.fragment(run_every=60)
def check_clock():
    # Refresh the screen automatically; data downloads still obey their cache TTL.
    if (data.now_utc() - st.session_state["page_checked"]).total_seconds() >= 60:
        st.rerun()
    st.caption("Schedule checked every minute · source snapshots cached for 15 minutes")


def timestamp(value, zone):
    if not value:
        return "Not provided by source"
    return datetime.fromisoformat(value).astimezone(zone).strftime("%b %d, %I:%M %p %Z")


def logo(team):
    url = data.text(teams.get(team, {}).get("team_logo_espn"))
    image = logo_images.get(url)
    if image:
        return f'<img class="team-logo" src="{image}" alt="{escape(team)} logo">'
    return f'<span class="team-monogram">{escape(team)}</span>'


def team_color(team):
    color = data.text(teams.get(team, {}).get("team_color"))
    return color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#52657d"


def record(team):
    profile = model.team_profile(completed, {}, team)
    if not profile:
        return "0–0–0"
    return f"{profile['wins']}–{profile['losses']}–{profile['ties']}"


def team_name(team):
    return data.text(teams.get(team, {}).get("team_name"), team)


def form_html(profile):
    return "".join(f'<span class="form-{item.lower()}">{item}</span>' for item in profile["form"])


def choose_lineup(team, week, context):
    roster = data.roster_for_team(sources["rosters"]["rows"], team, season)
    report = data.report_for_team(sources["injuries"]["rows"], team, season, week)
    player_lookup = {}
    for person in roster:
        player_id = data.text(person.get("gsis_id"), data.text(person.get("full_name")))
        player_lookup[player_id] = person
    # A fresh report can include someone not present in the roster snapshot.
    for player_id, person in report.items():
        if player_id not in player_lookup:
            player_lookup[player_id] = person
            roster.append(person)

    def player_label(player_id):
        person = player_lookup[player_id]
        designation = data.text(report.get(player_id, {}).get("report_status"))
        status = f" · {designation}" if designation else ""
        return f"{data.text(person.get('full_name'))} · {data.text(person.get('position'))}{status}"

    default_out = []
    for player_id, person in report.items():
        if data.text(person.get("report_status")).lower() == "out":
            default_out.append(player_id)
    key = f"out_{team}_{context}"
    options = sorted(player_lookup, key=player_label)
    report_key = f"reported_out_{team}_{context}"
    latest_out = [player for player in default_out if player in options]
    previous = st.session_state.get(key)
    if previous is None or previous == st.session_state.get(report_key):
        # Follow report updates until the user deliberately makes a scenario override.
        st.session_state[key] = latest_out
    else:
        st.session_state[key] = [player for player in previous if player in options]
    st.session_state[report_key] = latest_out
    unavailable = st.multiselect(
        f"{team} unavailable players", options, format_func=player_label, key=key,
        placeholder="Choose players to sit out",
        help="Out designations come from this matchup week's report. You can override them for a scenario.",
    )
    if not roster:
        st.caption("Roster feed unavailable. Manual point adjustments still work below.")
    if report:
        st.caption(f"Week {int(week)} report · {len(default_out)} listed Out · source updated "
                   + timestamp(sources["injuries"].get("updated_at"), display_zone))
    else:
        st.caption(f"No Week {int(week)} injury report available for {team}; no older report substituted.")
    offensive, defensive = model.suggested_lineup_impact(roster, unavailable, sources["players"]["rows"], team)
    st.caption(f"Scenario suggestion: {offensive:.1f} points lost on offense; {defensive:.1f} extra conceded.")
    apply = st.checkbox(f"Apply {team} lineup adjustment", key=f"apply_{team}_{context}", value=False)
    if not apply:
        return 0.0, 0.0
    impact_context = context + "_" + "_".join(sorted(unavailable))
    offense = st.number_input(f"{team} points lost on offense", 0.0, 15.0, offensive, 0.1,
                              key=f"offense_{team}_{impact_context}")
    defense = st.number_input(f"{team} extra points conceded", 0.0, 15.0, defensive, 0.1,
                              key=f"defense_{team}_{impact_context}")
    st.caption("Adjustments are estimates added to recent form. Use zero for absences already reflected in those games.")
    return offense, defense


now = data.now_utc()
st.session_state["page_checked"] = now
season = data.current_season(now)
header_left, header_right = st.columns([5, 1], vertical_alignment="center")
with header_left:
    st.html(f'<div class="brand"><span class="brand-icon">🏈</span><div><div class="eyebrow">MATCHUP LAB / {season} SEASON</div>'
            '<h1>NFL Game Predictor<span class="blue-dot">.</span></h1>'
            '<p>Current-season matchups. Your game-day scenarios.</p></div></div>')
with header_right:
    if st.button("↻ Check updates", width="stretch", help="Uses the shared cache until its 15-minute expiry."):
        st.rerun()
    display_choice = st.selectbox("Kickoff time zone", ["Automatic (browser)"] + sorted(available_timezones()))
    detected_zone = getattr(st.context, "timezone", None)
    if display_choice == "Automatic (browser)":
        zone_name = detected_zone or "UTC"
    else:
        zone_name = display_choice
    display_zone = ZoneInfo(zone_name)
    st.caption(zone_name if detected_zone or display_choice != "Automatic (browser)" else "UTC · browser zone unavailable")

try:
    with st.spinner("Loading the latest available season data…"):
        sources = get_sources(season)
except RuntimeError as error:
    st.error(str(error))
    st.stop()

games = data.season_games(sources["games"]["rows"], season)
completed = data.completed_games(games, now)
upcoming = data.upcoming_games(games, now)
teams = {}
for row in sources["teams"]["rows"]:
    teams[data.team_code(row.get("team_abbr"))] = row
logo_urls = tuple(sorted({data.text(row.get("team_logo_espn")) for row in teams.values()} - {""}))
logo_images = get_logos(logo_urls) if logo_urls else {}
team_options = sorted(set(game[side] for game in games for side in ("home_team", "away_team")))
if len(team_options) < 2:
    st.info(f"The {season} season schedule is not available yet. Refresh when the source publishes it.")
    st.stop()

latest_result = completed[-1]["gameday"] if completed else "No completed games yet"
fetched = timestamp(sources["games"].get("fetched_at"), display_zone)
st.html(f'<div class="data-strip"><span><i></i> CURRENT-SEASON SNAPSHOT</span>'
        f'<span>Results through {escape(str(latest_result))}</span><span>Fetched {escape(fetched)}</span></div>')
if completed and (now - completed[-1]["kickoff"]).days > 10:
    st.info("No new completed game has appeared in the feed for over 10 days. Check the source timestamps before using these estimates.")
failed = [name for name, source in sources.items() if source.get("error") and name != "games"]
if failed:
    st.warning("Some feeds are unavailable: " + ", ".join(failed) + ". Their values stay unavailable; they will be retried after the cache expires.")

lab, props_tab, results_tab = st.tabs(["Matchup Lab", "Player Lines", "Model Results"])
with lab:
    weeks = schedule.weeks_in_order(games)
    active_week = schedule.current_week(games, now)
    week_options = ["Automatic"] + weeks
    selected_week = st.selectbox("NFL week", week_options,
        format_func=lambda key: "This week · automatic" if key == "Automatic" else schedule.week_label(key), key="slate_week")
    selected_week = active_week if selected_week == "Automatic" else selected_week
    slate = [game for game in games if schedule.week_key(game) == selected_week]
    st.html(f'<div class="section-label">THIS WEEK <span>{escape(schedule.week_label(selected_week))} · {len(slate)} games</span></div>')
    st.caption("The full NFL week stays together, including Thursday and Monday. Automatic advances after all results are reported.")
    for start in range(0, len(slate), 4):
        cards = st.columns(4)
        for column, game in zip(cards, slate[start:start + 4]):
            with column:
                with st.container(border=True):
                    away, home = game["away_team"], game["home_team"]
                    state = schedule.game_state(game, data.now_utc())
                    status_class = "upcoming" if state == "Upcoming" else "locked"
                    badges = " · Divisional" if game.get("div_game") == 1 else ""
                    st.html(f'<div class="fixture-card" style="--away:{team_color(away)};--home:{team_color(home)}">'
                        f'<div class="fixture-status {status_class}">{escape(state + badges)}</div>'
                        f'<div class="fixture-logos">{logo(away)}<span>@</span>{logo(home)}</div>'
                        f'<div class="fixture-names"><div><b>{escape(away)}</b><small>{record(away)}</small></div>'
                        f'<div><b>{escape(home)}</b><small>{record(home)}</small></div></div></div>')
                    local = game["kickoff"].astimezone(display_zone) if game["kickoff"] else None
                    st.caption(local.strftime("%a %b %d · %I:%M %p %Z") if local else f"{game['gameday']} · Time TBA")
                    if state == "Final":
                        st.caption(f"Final: {away} {int(game['away_score'])} · {home} {int(game['home_score'])}")
                    if st.button(f"{away} @ {home}", key=f"fixture_{game['game_id']}", width="stretch"):
                        st.session_state["matchup_mode"] = "Scheduled games"
                        st.session_state["scheduled_game"] = game["game_id"]
    if selected_week[1] == "REG":
        playing = {game[side] for game in slate for side in ("away_team", "home_team")}
        byes = sorted(set(team_options) - playing)
        if byes:
            st.caption("No scheduled game this week: " + ", ".join(byes))

    modes = ["Scheduled games", "Custom matchup"] if slate else ["Custom matchup"]
    if st.session_state.get("matchup_mode") not in modes:
        st.session_state["matchup_mode"] = modes[0]
    mode = st.radio("Matchup mode", modes, horizontal=True, key="matchup_mode", label_visibility="collapsed")
    chosen = None
    if mode == "Scheduled games":
        lookup = {game["game_id"]: game for game in slate}
        ids = list(lookup)
        if st.session_state.get("scheduled_game") not in ids:
            eligible = [game_id for game_id in ids if not schedule.lock_reason(lookup[game_id], data.now_utc())]
            st.session_state["scheduled_game"] = eligible[0] if eligible else ids[0]

        def game_label(game_id):
            game = lookup[game_id]
            return f"{team_name(game['away_team'])} at {team_name(game['home_team'])} · {game['gameday']}"

        selected = st.selectbox("Scheduled matchup", ids, format_func=game_label, key="scheduled_game")
        chosen = lookup[selected]
        first_team, second_team = chosen["away_team"], chosen["home_team"]
        context = chosen["game_id"]
        week = chosen["week"]
    else:
        first_col, second_col = st.columns(2)
        with first_col:
            first_team = st.selectbox("First team", team_options, index=team_options.index("BUF") if "BUF" in team_options else 0,
                                      format_func=team_name, key="custom_first")
        with second_col:
            second_options = [team for team in team_options if team != first_team]
            if st.session_state.get("custom_second") not in second_options:
                st.session_state["custom_second"] = "KC" if "KC" in second_options else second_options[0]
            second_team = st.selectbox("Second team", second_options, format_func=team_name, key="custom_second")
        context = f"custom_{first_team}_{second_team}"
        team_upcoming = [game for game in upcoming if first_team in (game["home_team"], game["away_team"])]
        week = team_upcoming[0]["week"] if team_upcoming else selected_week[2]
        st.caption("Unscheduled what-if scenario · not a recorded prediction for an official game")

    board, settings = st.columns([2.15, 1], gap="large")
    with settings:
        with st.container(border=True):
            st.html('<div class="panel-heading">Game-day settings</div>')
            window_label = st.selectbox("Team form", ["Last 5 games", "Season to date"])
            window = 5 if window_label == "Last 5 games" else 0
            st.caption("All statistics come from this season's completed games.")
            venues = {}
            for game in games:
                stadium_id = data.text(game.get("stadium_id"))
                if stadium_id:
                    venues[stadium_id] = game
            venue_ids = sorted(venues, key=lambda sid: data.text(venues[sid].get("stadium"), sid))
            default_venue = data.text(chosen.get("stadium_id")) if chosen else ""
            if not default_venue:
                first_home = [game for game in games if game["home_team"] == first_team and game.get("location") != "Neutral"]
                default_venue = data.text(first_home[-1].get("stadium_id")) if first_home else venue_ids[0]
            venue = st.selectbox("Stadium", venue_ids, index=venue_ids.index(default_venue) if default_venue in venue_ids else 0,
                                 format_func=lambda sid: data.text(venues[sid].get("stadium"), sid), key=f"venue_{context}")
            home_choices = [f"{first_team} home", f"{second_team} home", "Neutral site"]
            if chosen and chosen.get("location") == "Neutral":
                default_home = 2
            else:
                default_home = 1 if chosen else 0
            home_choice = st.selectbox("Home-field advantage", home_choices, index=default_home, key=f"home_{context}")
            home_side = {home_choices[0]: "first", home_choices[1]: "second", "Neutral site": "neutral"}[home_choice]
            st.caption("Changing a stadium does not assign home-field advantage automatically.")
            stadium = next((row for row in sources["stadiums"]["rows"] if data.text(row.get("stadium_id")) == venue), {})
            roof = data.text(chosen.get("roof")) if chosen and venue == default_venue else data.text(venues[venue].get("roof"))
            known_dome = data.text(stadium.get("roof_type")).lower() in ("dome", "indoors", "indoor", "closed")
            indoor = st.toggle("Indoor / roof closed", value=roof in ("dome", "closed") or (not roof and known_dome), key=f"roof_{context}_{venue}")
            if roof not in ("dome", "closed", "open", "outdoors") and not known_dome:
                st.caption("Roof status is unconfirmed. Choose the setting for your scenario.")
            weather = None
            weather_modes = ["Set conditions"]
            if chosen and stadium and chosen.get("kickoff"):
                weather_modes.insert(0, "Kickoff forecast")
            elif chosen and not data.text(chosen.get("gametime")):
                st.caption("Kickoff time is TBA; weather is a manual scenario.")
            weather_mode = st.selectbox("Weather source", weather_modes, key=f"weather_mode_{context}_{venue}")
            if weather_mode == "Kickoff forecast" and not indoor:
                try:
                    with st.spinner("Getting kickoff forecast…"):
                        weather = get_forecast(stadium, chosen["kickoff"])
                    st.caption("Open-Meteo · " + timestamp(weather["forecast_hour"], display_zone))
                except Exception:
                    st.info("Kickoff forecast unavailable. Set the conditions below; these are manual assumptions.")
            weather_context = f"{context}_{venue}_{weather_mode}_{weather.get('fetched_at') if weather else 'manual'}"
            defaults = {"temperature": weather["temperature"] if weather else 65,
                        "wind": weather["wind"] if weather else 0,
                        "precipitation": weather["precipitation"] if weather else "Dry"}
            temperature = st.slider("Temperature (°F)", -20, 115, max(-20, min(115, defaults["temperature"])), key=f"temp_{weather_context}", disabled=indoor)
            wind = st.slider("Wind (mph)", 0, 60, max(0, min(60, defaults["wind"])), key=f"wind_{weather_context}", disabled=indoor)
            precipitation = st.selectbox("Precipitation", ["Dry", "Rain", "Snow"], index=["Dry", "Rain", "Snow"].index(defaults["precipitation"]), key=f"precip_{weather_context}", disabled=indoor)
            conditions = {"temperature": temperature, "wind": wind, "precipitation": precipitation, "indoor": indoor}
            if indoor:
                weather_label = "Indoor conditions · outdoor weather ignored"
            elif weather and (temperature, wind, precipitation) == (weather["temperature"], weather["wind"], weather["precipitation"]):
                weather_label = "Kickoff forecast"
            else:
                weather_label = "Manual weather scenario"
            st.caption(weather_label)
            with st.expander("Lineups & injuries", expanded=False):
                st.caption("Review reported availability or choose a hypothetical lineup. Point adjustments are optional estimates.")
                first_offense, first_defense = choose_lineup(first_team, week, context)
                second_offense, second_defense = choose_lineup(second_team, week, context)
            locked = schedule.lock_reason(chosen, data.now_utc()) if chosen else None
            run = st.button("Run 10,000 simulations", type="primary", width="stretch", key="run_simulation", disabled=bool(locked))

    prediction = None
    profiles = [model.team_profile(completed, model.stats_index(sources["stats"]["rows"]), team, window) for team in (first_team, second_team)]
    evaluation = get_evaluation(completed, window)
    with board:
        # Recheck the server clock after network requests and before any prediction.
        locked = schedule.lock_reason(chosen, data.now_utc()) if chosen else None
        if locked:
            st.info(locked)
            saved = st.session_state.get("pregame_snapshots", {}).get(chosen["game_id"])
            if saved:
                saved_prediction = saved["prediction"]
                st.write(f"Saved pregame estimate: **{saved['away']} {saved_prediction['first_score']:.1f} · "
                         f"{saved['home']} {saved_prediction['second_score']:.1f}**")
                st.caption("Saved " + timestamp(saved["saved_at"], display_zone) + " · " + saved["form"])
            st.caption("Choose an upcoming game or use a clearly labeled custom what-if scenario.")
        elif any(profile is None for profile in profiles):
            st.info("Both teams need completed games in the current season before this model can estimate a matchup.")
        else:
            first, second = profiles
            prediction = model.predict(first, second, home_side, conditions, first_offense, second_offense,
                                       evaluation["margin_sd"], first_defense, second_defense)
            base = model.predict(first, second, home_side, margin_sd=evaluation["margin_sd"])
            probability = prediction["first_probability"] * 100
            favored = first_team if probability >= 50 else second_team
            location_label = data.text(venues[venue].get("stadium"), venue)
            st.html(f'''<div class="scoreboard" style="--away:{team_color(first_team)};--home:{team_color(second_team)}">
                <div class="board-top"><span>ESTIMATED MATCHUP</span><span>{escape(location_label)}</span></div>
                <div class="score-grid"><div class="team-block">{logo(first_team)}<h2>{escape(team_name(first_team))}</h2><div class="record">{first['wins']}–{first['losses']}–{first['ties']} <span class="form">{form_html(first)}</span></div></div>
                <div class="score-center"><div class="scores"><strong>{prediction['first_score']:.1f}</strong><span>{'@' if chosen else 'VS'}</span><strong>{prediction['second_score']:.1f}</strong></div><div class="score-sub">Expected points · {escape(favored)} favored</div></div>
                <div class="team-block">{logo(second_team)}<h2>{escape(team_name(second_team))}</h2><div class="record">{second['wins']}–{second['losses']}–{second['ties']} <span class="form">{form_html(second)}</span></div></div></div>
                <div class="prob-label"><span>{escape(first_team)} {probability:.1f}%</span><span>WIN CHANCE · TIES EXCLUDED</span><span>{escape(second_team)} {100-probability:.1f}%</span></div>
                <div class="prob-bar"><div style="width:{probability:.3f}%"></div></div>
                <div class="board-foot">{escape(window_label)} · {first['sample']} / {second['sample']} games used · {escape(weather_label)}</div></div>''')
            st.caption("First-model estimates. Score numbers are averages across possible games, so decimals are intentional. Probabilities are conditional on a decisive result.")
            left_stat, right_stat = st.columns(2)
            with left_stat:
                with st.container(border=True):
                    st.markdown("#### Projected team stats")
                    projected = prediction["projections"]
                    table = {"Stat": ["Passing yards", "Rushing yards", "Turnovers"]}
                    for index, team in enumerate((first_team, second_team)):
                        values = projected[index]
                        table[team] = ["—" if values[field] is None else f"{values[field]:.1f}" for field in ("passing", "rushing", "turnovers")]
                    st.dataframe(pd.DataFrame(table).set_index("Stat"), width="stretch")
                    st.caption("Opponent-adjusted averages; these stat projections are not yet independently validated.")
            with right_stat:
                with st.container(border=True):
                    st.markdown("#### Why this estimate?")
                    st.write(f"**{first_team}:** {first['scored']:.1f} scored / {first['allowed']:.1f} allowed per game.")
                    st.write(f"**{second_team}:** {second['scored']:.1f} scored / {second['allowed']:.1f} allowed per game.")
                    st.caption("Form: " + window_label + ". Home-field assumption: 2 points in the margin; zero at neutral sites.")
                    change = prediction["margin"] - base["margin"]
                    st.write(f"Scenario shifts the {first_team} margin by **{change:+.1f} points**.")
            sample_key = str((context, venue, home_side, window, conditions, prediction))
            if run:
                bins = model.simulate(prediction)
                saved_at = data.now_utc()
                if chosen and schedule.lock_reason(chosen, saved_at):
                    st.warning("Kickoff has arrived. This simulation was not saved.")
                else:
                    st.session_state["simulation"] = {"key": sample_key, "bins": bins}
                    if chosen:
                        snapshots = st.session_state.setdefault("pregame_snapshots", {})
                        snapshots[chosen["game_id"]] = {"saved_at": saved_at.isoformat(),
                            "away": first_team, "home": second_team, "prediction": prediction,
                            "conditions": conditions.copy(), "home_field": home_choice,
                            "venue": venue, "form": window_label,
                            "lineup_points": [first_offense, first_defense, second_offense, second_defense]}
            simulation = st.session_state.get("simulation", {})
            with st.container(border=True):
                st.markdown("#### Explore possible outcomes")
                if simulation.get("key") == sample_key:
                    bins = simulation["bins"]
                    chart = pd.DataFrame({"Margin (first team minus second)": list(bins), "Simulated games": list(bins.values())})
                    st.bar_chart(chart, x="Margin (first team minus second)", y="Simulated games", color="#378bff", width="stretch")
                    st.caption(f"10,000 illustrative outcomes. Positive margins favor {first_team}; negative margins favor {second_team}. More simulations reduce sampling noise, not model error.")
                else:
                    st.caption("Use Run 10,000 simulations to see the range of possible margins for these settings.")
            if first["stat_games"] < first["sample"] or second["stat_games"] < second["sample"]:
                st.caption(f"Detailed stat coverage: {first_team} {first['stat_games']}/{first['sample']} games; {second_team} {second['stat_games']}/{second['sample']} games. Unavailable fields stay blank.")

with props_tab:
    unavailable = set(st.session_state.get(f"out_{first_team}_{context}", []))
    unavailable.update(st.session_state.get(f"out_{second_team}_{context}", []))
    prop_ui.render(chosen, season, sources, teams, completed, conditions, unavailable,
                   prediction, evaluation, display_zone)

with results_tab:
    st.subheader("Measure the model")
    st.write(f"{season} regular season · {window_label} · predictions use only games from earlier weeks.")
    evaluation = get_evaluation(completed, window)
    if evaluation["games"]:
        a, b, c, d = st.columns(4)
        a.metric("Winner accuracy", f"{evaluation['accuracy']:.1%}", border=True)
        b.metric("Always pick home", f"{evaluation['home_accuracy']:.1%}", border=True)
        c.metric("Score error / team", f"{evaluation['score_mae']:.1f} pts", border=True)
        d.metric("Games evaluated", evaluation["games"], border=True)
        st.caption(f"Probability error (Brier score): {evaluation['brier']:.3f}; lower is better. Actual ties are excluded from winner accuracy and Brier score.")
        if evaluation["accuracy"] <= evaluation["home_accuracy"]:
            st.info("This version has not beaten the home-team baseline on this sample. These results are here to guide improvement.")
        st.write("Each team needs at least three earlier games. All games in the same week are predicted before that week's results are added. The spread uncertainty is estimated from earlier prediction errors.")
    else:
        st.info("Not enough completed games to evaluate this season yet. Results appear after both teams have at least three earlier games.")
    st.info("This evaluates the base score model only. Injury and weather adjustments are editable assumptions, not measured causal effects. Player-stat projections and scenario changes need separate validation.")
    with st.expander("How the first model works"):
        st.markdown("1. Average a team's recent points scored with its opponent's points allowed.\n2. Apply the stated home-field adjustment.\n3. Apply any weather or lineup scenario you choose.\n4. Estimate win chances using the spread of previous prediction errors.\n5. Simulate possible margins using that same uncertainty.")
        st.write("Historical results are evaluation records, not all-time ratings. Matchups and team summaries always use the current season. A simple model gives us a readable baseline to improve.")

with st.expander("Data sources & freshness"):
    source_rows = []
    for name, source in sources.items():
        source_rows.append({"Feed": name.title(), "Source updated": timestamp(source.get("updated_at"), display_zone),
                            "Fetched": timestamp(source.get("fetched_at"), display_zone), "Status": "Unavailable" if source.get("error") else "Available"})
    st.dataframe(source_rows, hide_index=True, width="stretch")
    st.markdown("[NFL data: nflverse](https://github.com/nflverse/nflverse-data) · [Stadium coordinates: greerreNFL](https://github.com/greerreNFL/Stadiums) · [Forecasts: Open-Meteo](https://open-meteo.com/)")
    st.caption("Sources refresh on their own publication schedules. Fetched time is not the same as source update time. Shared caches expire after 15 minutes; Check updates respects that limit. This is not a live-play feed.")

st.html('<div class="footer">NFL GAME PREDICTOR <span>Built to explore. Measured to improve.</span></div>')
check_clock()
