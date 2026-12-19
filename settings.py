"""Official game conditions and optional, clearly labeled scenario controls."""

import streamlit as st

import data
import model


@st.cache_data(ttl=1800, max_entries=64, show_spinner="Checking kickoff weather…")
def get_forecast(stadium, kickoff):
    return data.forecast_for_game(stadium, kickoff)


def venue_info(game, games, home, stadiums):
    if game:
        venue = game
    else:
        home_games = [row for row in games if row["home_team"] == home and row.get("location") != "Neutral"]
        venue = home_games[-1] if home_games else {}
    venue_id = data.text(venue.get("stadium_id"))
    stadium = next((row for row in stadiums if data.text(row.get("stadium_id")) == venue_id), {})
    roof = data.text(venue.get("roof")).lower()
    if roof in ("dome", "closed"):
        indoor = True
    elif roof in ("outdoors", "open"):
        indoor = False
    elif data.text(stadium.get("roof_type")).lower() in ("dome", "indoors", "indoor", "closed"):
        indoor = True
    else:
        indoor = None
    return {"id": venue_id, "name": data.text(venue.get("stadium"), "Venue unavailable"),
            "stadium": stadium, "indoor": indoor}


def actual_conditions(game, venue):
    if venue["indoor"] is True:
        return {"indoor": True}, "Indoor · weather has no effect", None
    if game and game.get("kickoff") and game["kickoff"] <= data.now_utc():
        return {}, "Game started · pregame forecast locked", None
    if venue["indoor"] is None:
        return {}, "Roof status unconfirmed · weather adjustment unavailable", None
    if game and game.get("kickoff") and venue["stadium"]:
        try:
            forecast = get_forecast(venue["stadium"], game["kickoff"])
            conditions = {name: forecast[name] for name in ("temperature", "wind", "precipitation")}
            conditions["indoor"] = False
            label = f"{forecast['temperature']}°F · {forecast['wind']} mph · {forecast['precipitation']}"
            return conditions, label, forecast
        except Exception:
            pass
    return {"indoor": False}, "Kickoff forecast unavailable · base estimate", None


def reported_out(sources, team, season, week):
    report = data.report_for_team(sources["injuries"]["rows"], team, season, week)
    return {player_id for player_id, row in report.items() if data.text(row.get("report_status")).lower() == "out"}


def sync_availability(sources, team, season, week, context):
    latest = sorted(reported_out(sources, team, season, week))
    key = f"out_{team}_{context}"
    report_key = f"reported_out_{team}_{context}"
    previous = st.session_state.get(key)
    if previous is None or previous == st.session_state.get(report_key):
        st.session_state[key] = latest
    st.session_state[report_key] = latest
    return set(st.session_state[key])


def reset(context):
    for key in list(st.session_state):
        if key.startswith(f"advanced_{context}_") or (key.startswith(("out_", "reported_out_")) and key.endswith("_" + context)):
            del st.session_state[key]


def lineup_controls(sources, team, season, week, context):
    roster = data.roster_for_team(sources["rosters"]["rows"], team, season)
    report = data.report_for_team(sources["injuries"]["rows"], team, season, week)
    people = {data.text(row.get("gsis_id"), data.text(row.get("full_name"))): row for row in roster}
    people.update({key: value for key, value in report.items() if key not in people})
    key = f"out_{team}_{context}"
    # A report update or roster move must not leave invalid widget selections.
    st.session_state[key] = [player for player in st.session_state.get(key, []) if player in people]

    def label(player):
        row = people[player]
        status = data.text(report.get(player, {}).get("report_status"))
        return f"{data.text(row.get('full_name'))} · {data.text(row.get('position'))}" + (f" · {status}" if status else "")

    unavailable = st.multiselect(f"{team} unavailable players", sorted(people, key=label),
                                 format_func=label, key=key, placeholder="Reported Out players are filled in")
    if not report:
        st.caption(f"No Week {int(week)} injury report for {team}; availability is unconfirmed.")
    else:
        st.caption(f"Week {int(week)} report · {len(reported_out(sources, team, season, week))} listed Out")
    return set(unavailable), list(people.values())


def render(game, games, sources, away, home, season, week, context):
    venue = venue_info(game, games, home, sources["stadiums"]["rows"])
    actual, weather_label, forecast = actual_conditions(game, venue)
    prefix = f"advanced_{context}_"
    for team in (away, home):
        sync_availability(sources, team, season, week, context)
    with st.expander("Advanced settings", expanded=False, icon=":material/tune:"):
        st.caption("Actual venue, kickoff weather and matching-week injury reports are filled in. Changes below are what-if scenarios.")
        st.button("Reset to actual conditions", key=f"reset_{context}", on_click=reset, args=(context,))
        left, right = st.columns(2)
        with left:
            window_label = st.selectbox("Team form", ["Season to date", "Last 5 games"], key=prefix + "form")
            actual_home = "Neutral" if game and game.get("location") == "Neutral" else f"{home} home"
            home_choice = st.segmented_control("Home-field advantage", [f"{away} home", "Neutral", f"{home} home"],
                                               default=actual_home, key=prefix + "home") or actual_home
            st.caption("Venue: " + venue["name"] + ". Home-field changes affect the scoring assumption, not the official game location.")
        with right:
            roof = st.segmented_control("Roof conditions", ["Automatic", "Indoor", "Outdoor"], default="Automatic", key=prefix + "roof") or "Automatic"
            manual_weather = st.toggle("Set my own weather", key=prefix + "manual_weather")
            temperature = st.slider("Temperature (°F)", -20, 115, max(-20, min(115, actual.get("temperature", 65))), key=prefix + "temperature", disabled=not manual_weather)
            wind = st.slider("Wind (mph)", 0, 60, max(0, min(60, actual.get("wind", 0))), key=prefix + "wind", disabled=not manual_weather)
            precipitation = st.selectbox("Precipitation", ["Dry", "Rain", "Snow"], index=["Dry", "Rain", "Snow"].index(actual.get("precipitation", "Dry")), key=prefix + "precipitation", disabled=not manual_weather)
            if not forecast and not actual.get("indoor"):
                st.caption("Weather controls are scenario defaults until you enable them; they are not a confirmed forecast.")
        st.markdown("**Availability**")
        first, second = st.columns(2)
        with first:
            away_out, away_roster = lineup_controls(sources, away, season, week, context)
        with second:
            home_out, home_roster = lineup_controls(sources, home, season, week, context)
        use_points = st.toggle("Apply extra injury point assumptions", key=prefix + "injury_points")
        impacts = [0.0, 0.0, 0.0, 0.0]
        if use_points:
            st.caption("Experimental assumptions. Use zero for an absence already reflected in recent form; replacement quality is not measured.")
            for index, (team, roster, unavailable) in enumerate(((away, away_roster, away_out), (home, home_roster, home_out))):
                offense, defense = model.suggested_lineup_impact(roster, unavailable, sources["players"]["rows"], team)
                impacts[index * 2] = st.number_input(f"{team} points lost on offense", 0.0, 15.0, offense, .1, key=prefix + team + "_offense")
                impacts[index * 2 + 1] = st.number_input(f"{team} extra points conceded", 0.0, 15.0, defense, .1, key=prefix + team + "_defense")
    conditions = actual.copy()
    changed = home_choice != actual_home or roof != "Automatic" or manual_weather or use_points
    if roof != "Automatic":
        conditions["indoor"] = roof == "Indoor"
        weather_label = "Indoor scenario" if roof == "Indoor" else "Outdoor scenario · forecast may be unavailable"
    if manual_weather:
        conditions.update(temperature=temperature, wind=wind, precipitation=precipitation)
        weather_label = "Manual weather scenario"
    if conditions.get("indoor"):
        weather_label = "Indoor scenario" if changed else "Indoor · weather has no effect"
    if away_out != reported_out(sources, away, season, week) or home_out != reported_out(sources, home, season, week):
        changed = True
    return {"venue": venue, "conditions": conditions, "weather_label": weather_label, "forecast": forecast,
            "window": 0 if window_label == "Season to date" else 5, "window_label": window_label,
            "home_side": "first" if home_choice == f"{away} home" else "second" if home_choice == f"{home} home" else "neutral",
            "home_choice": home_choice, "unavailable": away_out | home_out, "impacts": impacts, "scenario": changed}
