"""A readable first model: team averages, opponent averages, and simulations.

This is a baseline to measure and improve, not a claim of proven accuracy.
"""

from math import sqrt
from random import Random
from statistics import NormalDist, stdev

import pandas as pd

from data import team_code


HOME_EDGE = 2.0  # Assumed difference in points; neutral sites get no home edge.
DEFAULT_MARGIN_SD = 14.0


def average(values):
    return sum(values) / len(values) if values else None


def number(row, key):
    value = row.get(key)
    return 0.0 if value is None or pd.isna(value) else float(value)


def team_profile(games, stats, team, window=5):
    team_games = []
    wins = losses = ties = 0
    for game in games:
        if team not in (game["home_team"], game["away_team"]):
            continue
        home = game["home_team"] == team
        scored = game["home_score"] if home else game["away_score"]
        allowed = game["away_score"] if home else game["home_score"]
        wins += scored > allowed
        losses += scored < allowed
        ties += scored == allowed
        team_games.append((game, scored, allowed))
    if not team_games:
        return None

    selected = team_games[-window:] if window else team_games
    scored = [item[1] for item in selected]
    allowed = [item[2] for item in selected]
    passing, rushing, turnovers, passing_allowed, rushing_allowed, takeaways = [], [], [], [], [], []
    for game, _, _ in selected:
        opponent = game["away_team"] if team == game["home_team"] else game["home_team"]
        own = stats.get((game["game_id"], team))
        other = stats.get((game["game_id"], opponent))
        if own:
            passing.append(number(own, "passing_yards"))
            rushing.append(number(own, "rushing_yards"))
            turnovers.append(number(own, "passing_interceptions") + number(own, "fumbles_lost_total"))
        if other:
            passing_allowed.append(number(other, "passing_yards"))
            rushing_allowed.append(number(other, "rushing_yards"))
            takeaways.append(number(other, "passing_interceptions") + number(other, "fumbles_lost_total"))

    form = []
    for _, points, conceded in team_games[-5:]:
        form.append("W" if points > conceded else "L" if points < conceded else "T")
    return {
        "team": team, "games": len(team_games), "sample": len(selected),
        "wins": wins, "losses": losses, "ties": ties, "form": form,
        "scored": average(scored), "allowed": average(allowed),
        "passing": average(passing), "rushing": average(rushing),
        "turnovers": average(turnovers), "takeaways": average(takeaways),
        "passing_allowed": average(passing_allowed), "rushing_allowed": average(rushing_allowed),
        "stat_games": len(passing),
    }


def stats_index(rows):
    index = {}
    for row in rows:
        index[(row.get("game_id"), team_code(row.get("team")))] = row
    return index


def combined(first, second):
    if first is None or second is None:
        return None
    return (first + second) / 2


def weather_effect(conditions):
    # These initial scenario coefficients are explicit assumptions, not fitted effects.
    if conditions.get("indoor"):
        return 1.0, 1.0
    wind = max(0, conditions.get("wind", 0) - 10)
    passing_loss = min(0.18, wind * 0.006)
    if conditions.get("precipitation") == "Rain":
        passing_loss += 0.04
    elif conditions.get("precipitation") == "Snow":
        passing_loss += 0.08
    if conditions.get("temperature", 65) < 25:
        passing_loss += 0.02
    return max(0.8, 1 - passing_loss * 0.55), max(0.65, 1 - passing_loss)


def predict(first, second, home_side="first", conditions=None, first_impact=0.0,
            second_impact=0.0, margin_sd=DEFAULT_MARGIN_SD,
            first_defense=0.0, second_defense=0.0):
    first_score = (first["scored"] + second["allowed"]) / 2
    second_score = (second["scored"] + first["allowed"]) / 2
    if home_side == "first":
        first_score += HOME_EDGE / 2
        second_score -= HOME_EDGE / 2
    elif home_side == "second":
        first_score -= HOME_EDGE / 2
        second_score += HOME_EDGE / 2
    scoring_factor, passing_factor = weather_effect(conditions or {})
    first_score = max(1.0, (first_score - first_impact + second_defense) * scoring_factor)
    second_score = max(1.0, (second_score - second_impact + first_defense) * scoring_factor)
    margin = first_score - second_score
    probability = NormalDist(0, max(1, margin_sd)).cdf(margin)

    projections = []
    for own, other, impact in ((first, second, first_impact), (second, first, second_impact)):
        passing = combined(own["passing"], other["passing_allowed"])
        rushing = combined(own["rushing"], other["rushing_allowed"])
        turnovers = combined(own["turnovers"], other["takeaways"])
        if passing is not None:
            passing *= passing_factor * max(0.6, 1 - impact / 35)
        if rushing is not None:
            rushing *= max(0.75, 1 - impact / 60)
        projections.append({"passing": passing, "rushing": rushing, "turnovers": turnovers})
    return {
        "first_score": first_score, "second_score": second_score,
        "first_probability": probability, "margin": margin,
        "margin_sd": margin_sd, "projections": projections,
    }


def simulate(prediction, count=10000):
    rng = Random(42)  # Same scenario, same random sample: comparisons stay meaningful.
    bins = {value: 0 for value in range(-50, 55, 5)}
    for _ in range(count):
        margin = rng.gauss(prediction["margin"], prediction["margin_sd"])
        bucket = max(-50, min(50, int(margin // 5) * 5))
        bins[bucket] += 1
    return bins


def evaluate(games, window=5):
    """Walk forward by week. Each prediction uses only earlier weeks' results."""
    weeks = sorted(set(game["week"] for game in games))
    history, margin_errors, score_errors, probability_errors = [], [], [], []
    total_errors = []
    correct = home_correct = decisions = 0
    for week in weeks:
        this_week = [game for game in games if game["week"] == week]
        # This UI evaluates the regular season; playoff weeks aren't mixed in.
        this_week = [game for game in this_week if game["game_type"] == "REG"]
        new_errors = []
        for game in this_week:
            first = team_profile(history, {}, game["home_team"], window)
            second = team_profile(history, {}, game["away_team"], window)
            if not first or not second or min(first["games"], second["games"]) < 3:
                continue
            sd = max(8.0, sqrt(sum(e * e for e in margin_errors) / len(margin_errors))) if len(margin_errors) >= 20 else DEFAULT_MARGIN_SD
            location = "neutral" if game.get("location") == "Neutral" else "first"
            prediction = predict(first, second, home_side=location, margin_sd=sd)
            actual = game["home_score"] - game["away_score"]
            total_errors.append(game["home_score"] + game["away_score"]
                                - prediction["first_score"] - prediction["second_score"])
            new_errors.append(actual - prediction["margin"])
            score_errors.extend([abs(game["home_score"] - prediction["first_score"]),
                                 abs(game["away_score"] - prediction["second_score"])])
            if actual == 0:
                continue
            outcome = actual > 0
            correct += (prediction["first_probability"] >= 0.5) == outcome
            home_correct += outcome
            decisions += 1
            probability_errors.append((prediction["first_probability"] - int(outcome)) ** 2)
        margin_errors.extend(new_errors)
        history.extend(this_week)
    sd = max(8.0, sqrt(sum(e * e for e in margin_errors) / len(margin_errors))) if len(margin_errors) >= 20 else DEFAULT_MARGIN_SD
    return {
        "games": decisions, "accuracy": correct / decisions if decisions else None,
        "home_accuracy": home_correct / decisions if decisions else None,
        "score_mae": average(score_errors), "brier": average(probability_errors), "margin_sd": sd,
        "total_sd": stdev(total_errors) if len(total_errors) >= 20 else None,
        "total_samples": len(total_errors),
    }


def suggested_lineup_impact(roster, unavailable, player_stats, team):
    """An editable what-if estimate, weighted by observed offensive participation."""
    players = {}
    attempts = targets = carries = 0.0
    for player in player_stats:
        if team_code(player.get("recent_team")) != team:
            continue
        players[player.get("player_id")] = player
        attempts += number(player, "attempts")
        targets += number(player, "targets")
        carries += number(player, "carries")
    impact = defense = 0.0
    for person in roster:
        player_id = person.get("gsis_id")
        if player_id not in unavailable:
            continue
        stats = players.get(player_id, {})
        position = person.get("position")
        if position == "QB":
            impact += 4 * number(stats, "attempts") / max(1, attempts)
        elif position in ("WR", "TE", "RB", "FB"):
            impact += 3 * number(stats, "targets") / max(1, targets)
            impact += 1.5 * number(stats, "carries") / max(1, carries)
        elif position in ("OL", "OT", "OG", "C", "G", "T", "K", "LS"):
            impact += 0.25
        elif position in ("DL", "DE", "DT", "NT", "LB", "ILB", "OLB", "DB", "CB", "S", "FS", "SS"):
            defense += 0.25
    return round(min(12.0, impact), 1), round(min(12.0, defense), 1)
