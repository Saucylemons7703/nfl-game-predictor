"""Infer regular defenders from real snaps; apply small, explicit assumptions."""

import data
import model


REGULAR_SNAP_SHARE = 0.50
MIN_REGULAR_GAMES = 3
CORNERBACK_OUT_BOOST = 0.05
INTERIOR_LINEMAN_OUT_BOOST = 0.05


def adjustment(field, opponent, games, rosters, unavailable, snaps):
    result = {"factor": 1.0, "note": "", "status": "No extra defensive injury adjustment."}
    if field not in ("receiving_yards", "rushing_yards") or not unavailable:
        return result
    positions = ("CB",) if field == "receiving_yards" else ("DT", "NT")
    boost = CORNERBACK_OUT_BOOST if field == "receiving_yards" else INTERIOR_LINEMAN_OUT_BOOST
    sample_ids = {game["game_id"] for game in games[-5:]}
    if len(sample_ids) < MIN_REGULAR_GAMES:
        result["status"] = "Too few opponent games to infer regular defenders."
        return result
    rows = [row for row in snaps if row.get("game_id") in sample_ids
            and data.team_code(row.get("team")) == opponent]
    covered = {row["game_id"] for row in rows if 0 < model.number(row, "defense_pct") <= 1}
    if covered != sample_ids:
        result["status"] = "Opponent snap coverage incomplete; extra injury boost skipped."
        return result
    candidates = []
    for person in data.roster_for_team(rosters, opponent, games[-1]["season"]):
        if data.text(person.get("gsis_id")) not in unavailable:
            continue
        pfr_id = data.text(person.get("pfr_id"))
        if not pfr_id:
            continue
        # Match stable provider IDs, never guess a defender from a similar name.
        regular = {row["game_id"] for row in rows if row.get("pfr_player_id") == pfr_id
                   and row.get("position") in positions
                   and REGULAR_SNAP_SHARE <= model.number(row, "defense_pct") <= 1}
        if len(regular) >= MIN_REGULAR_GAMES:
            candidates.append((len(regular), data.text(person.get("full_name"), pfr_id)))
    if not candidates:
        result["status"] = "No unavailable opponent verified as a regular defender for this stat."
        return result
    # Apply once even with multiple absences; the fraction limits double counting.
    count, name = max(candidates)
    result["factor"] = 1 + boost * count / len(sample_ids)
    role = "CB" if field == "receiving_yards" else "interior lineman"
    result["note"] = f"{name} out · inferred regular {role} · ≥50% defensive snaps in {count}/{len(sample_ids)} opponent baseline games"
    result["status"] = "Starter status inferred from recent snaps, not an official starting lineup."
    return result
