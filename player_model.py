"""Small, inspectable player projections. These probabilities need validation."""

from math import ceil, exp, floor, sqrt
from statistics import NormalDist, mean, stdev

import pandas as pd

import data
import defense_roles
import model
from odds import normalized_name


MIN_GAMES = 5
MIN_OPPONENT_GAMES = 3
MIN_DEFENSE_FACTOR = 0.75  # Scenario safeguards, not fitted coefficients.
MAX_DEFENSE_FACTOR = 1.25
LEAN_THRESHOLD = 0.55     # A display rule, not evidence of profitable betting.
RECEIVING_WORKLOAD_BOOST = 0.10  # Editable assumptions, not measured injury effects.
RUSHING_WORKLOAD_BOOST = 0.25
MAX_WORKLOAD_BOOST = 0.25


def find_player(name, rosters, team_codes, season):
    matches = {}
    for team in team_codes:
        for person in data.roster_for_team(rosters, team, season):
            if normalized_name(person.get("full_name")) == normalized_name(name):
                player_id = data.text(person.get("gsis_id"))
                if player_id:
                    matches[player_id] = person
    return next(iter(matches.values())) if len(matches) == 1 else None


def probabilities(expected, spread, line, kind):
    """Yards use rounded normal outcomes; counts use a nonnegative Poisson model."""
    whole = float(line).is_integer()
    if kind == "count":
        if expected < 0 or line < 0:
            return None
        mass = exp(-expected)
        below = mass if 0 < line else 0.0
        push = mass if line == 0 else 0.0
        through = mass
        for value in range(1, floor(line) + 1):
            mass *= expected / value
            through += mass
            if value < line:
                below += mass
            elif whole:
                push = mass
        return {"Over": max(0.0, 1 - through), "Under": below, "Push": push if whole else 0.0}
    if not spread or spread <= 0:
        return None
    distribution = NormalDist(expected, spread)
    lower = line - 0.5 if whole else ceil(line) - 0.5
    upper = line + 0.5 if whole else ceil(line) - 0.5
    under = distribution.cdf(lower)
    over = 1 - distribution.cdf(upper)
    return {"Over": over, "Under": under, "Push": max(0.0, 1 - under - over)}


def workload_adjustment(person, field, weekly, sample_ids, rosters, unavailable):
    """One role-based boost, scaled by the missing teammate's baseline involvement."""
    receiving = field in ("receiving_yards", "receptions")
    rushing = field in ("rushing_yards", "carries")
    if not (receiving or rushing) or not unavailable or not sample_ids:
        return 1.0, ""
    team = data.team_code(person.get("team"))
    positions = ("WR", "TE", "RB", "FB") if receiving else ("RB",)
    teammates = {data.text(p.get("gsis_id")): p for p in
        data.roster_for_team(rosters, team, person.get("season")) if p.get("position") in positions}
    player_id = data.text(person.get("gsis_id"))
    if player_id not in teammates or player_id in unavailable:
        return 1.0, ""
    metric = "targets" if receiving else "carries"
    usage, involved = {}, {}
    for row in weekly:
        teammate = data.text(row.get("player_id"))
        if teammate not in teammates or row.get("game_id") not in sample_ids or data.team_code(row.get("team")) != team:
            continue
        amount = model.number(row, metric)
        if amount > 0:
            usage[teammate] = usage.get(teammate, 0) + amount
            involved.setdefault(teammate, set()).add(row["game_id"])
    ranked = sorted(usage, key=lambda pid: (-usage[pid], pid))
    if not ranked:
        return 1.0, ""
    if receiving:
        missing = [pid for pid in ranked[:2] if pid in unavailable]
        boost = RECEIVING_WORKLOAD_BOOST
    else:
        available = [pid for pid in ranked if pid not in unavailable]
        # Carry ties do not establish a clear starter or next back.
        if (ranked[0] not in unavailable or not available or player_id != available[0]
                or sum(usage[pid] == usage[ranked[0]] for pid in ranked) > 1
                or sum(usage[pid] == usage[player_id] for pid in available) > 1):
            return 1.0, ""
        missing, boost = [ranked[0]], RUSHING_WORKLOAD_BOOST
    if not missing:
        return 1.0, ""
    # If several receivers are out, apply this rule once, using the largest overlap.
    donor = max(missing, key=lambda pid: len(involved[pid]))
    overlap = len(involved[donor])
    factor = 1 + min(MAX_WORKLOAD_BOOST, boost * overlap / len(sample_ids))
    name = data.text(teammates[donor].get("full_name"), "Teammate")
    note = f"{name} out · {metric} in {overlap}/{len(sample_ids)} baseline games"
    return factor, note


def projection(person, field, kind, weekly, completed, team_stats, opponent, conditions, unavailable, rosters=(), defensive_snaps=()):
    player_id = data.text(person.get("gsis_id"))
    if player_id in unavailable:
        return {"error": "Marked unavailable in this lineup. Participation and void rules must be checked."}
    allowed_ids = {game["game_id"] for game in completed}
    team = data.team_code(person.get("team"))
    team_games = [game for game in completed if team in (game["home_team"], game["away_team"])]
    recent_ids = {game["game_id"] for game in team_games[-5:]}
    pass_attempts = {}
    for row in weekly:
        if row.get("game_id") in recent_ids and data.team_code(row.get("team")) == team:
            passer = row.get("player_id")
            pass_attempts[passer] = pass_attempts.get(passer, 0) + model.number(row, "attempts")
    primary = max(pass_attempts, key=pass_attempts.get) if pass_attempts else None
    if primary and pass_attempts[primary] > 0 and primary in unavailable:
        return {"error": "Recent primary quarterback is unavailable. Replacement effects are not modeled; no clear edge."}
    appearances = [row for row in weekly if row.get("player_id") == player_id
        and row.get("game_id") in allowed_ids and data.team_code(row.get("team")) == team]
    appearances.sort(key=lambda row: row.get("week", 0))
    selected = appearances[-5:]
    values = [float(row[field]) for row in selected if field in row and pd.notna(row[field])]
    if len(values) < MIN_GAMES:
        return {"error": "Fewer than five recent appearances with this stat. No clear edge."}
    league, defense, defense_games = [], [], []
    index = model.stats_index(team_stats)
    defense_field = "passing_yards" if field == "receiving_yards" else field
    for game in completed:
        for attacking, defending in ((game["home_team"], game["away_team"]),
                                      (game["away_team"], game["home_team"])):
            row = index.get((game["game_id"], attacking), {})
            value = row.get(defense_field)
            if value is not None and pd.notna(value):
                league.append(float(value))
                if defending == opponent:
                    defense.append(float(value))
                    defense_games.append(game)
    if len(defense) < MIN_OPPONENT_GAMES or not league or mean(league) <= 0:
        return {"error": "Opponent stat coverage is too thin. No clear edge."}
    defense_ratio = mean(defense[-5:]) / mean(league)
    defense_factor = max(MIN_DEFENSE_FACTOR, min(MAX_DEFENSE_FACTOR, defense_ratio))
    weather_factor = model.weather_effect(conditions)[1] if field in ("passing_yards", "receiving_yards") else 1.0
    workload_factor, workload_note = workload_adjustment(person, field, weekly,
        {row["game_id"] for row in selected}, rosters, unavailable)
    injury = defense_roles.adjustment(field, opponent, defense_games[-5:], rosters, unavailable, defensive_snaps)
    factor = defense_factor * weather_factor * workload_factor * injury['factor']
    expected = mean(values) * factor
    spread = stdev(values) * abs(factor) * sqrt(1 + 1 / len(values)) if kind == "yards" else None
    return {"expected": expected, "spread": spread, "kind": kind, "sample": len(values),
            "recent": values, "defense_factor": defense_factor, "weather_factor": weather_factor,
            "workload_factor": workload_factor, "workload_note": workload_note,
            "defensive_injury": injury,
            "usage": sum(model.number(row, key) for row in selected for key in ("attempts", "targets", "carries")),
            "error": None}


def compare(projection, line):
    values = probabilities(projection["expected"], projection.get("spread"), line, projection["kind"])
    if not values:
        return None
    decisive = values["Over"] + values["Under"]
    side = "Over" if values["Over"] >= values["Under"] else "Under"
    conditional = values[side] / decisive if decisive else 0.5
    return {"probabilities": values, "lean": side if conditional >= LEAN_THRESHOLD else "No clear edge"}
