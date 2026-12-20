"""NFL weeks and kickoff locks, kept separate from the prediction math."""

from data import text
from math import isfinite


def week_key(game):
    return (int(game["season"]), text(game.get("game_type")), int(game["week"]))


def weeks_in_order(games):
    # NFL week numbers keep Thursday through Monday together, even across New Year.
    kinds = {"REG": 0, "WC": 1, "DIV": 2, "CON": 3, "SB": 4}
    return sorted({week_key(game) for game in games},
                  key=lambda key: (key[0], kinds.get(key[1], 5), key[2]))


def game_state(game, now):
    status = text(game.get("status")).lower()
    if status in ("cancelled", "canceled"):
        return "Cancelled"
    if status == "postponed":
        return "Postponed"
    if status in ("in_progress", "live"):
        return "Live"
    scores = text(game.get("home_score")) and text(game.get("away_score"))
    if scores and game.get("kickoff") and game["kickoff"] <= now:
        return "Final"
    if game.get("kickoff") is None:
        return "Time TBA"
    if game["kickoff"] <= now:
        # A missing final score does not prove the game is currently live.
        return "Locked · awaiting result"
    return "Upcoming"


def current_week(games, now):
    weeks = weeks_in_order(games)
    for key in weeks:
        slate = [game for game in games if week_key(game) == key]
        if any(game_state(game, now) not in ("Final", "Cancelled") for game in slate):
            return key
    return weeks[-1] if weeks else None


def confirmed_final(game, now):
    """A recap needs real final scores, including valid regular-season ties."""
    if game_state(game, now) != 'Final':
        return False
    for side in ('away_score', 'home_score'):
        value = game.get(side)
        if (not isinstance(value, (int, float)) or isinstance(value, bool)
                or not isfinite(value) or value < 0 or not float(value).is_integer()):
            return False
    return game.get('game_type') == 'REG' or game['away_score'] != game['home_score']


def week_label(key):
    season, kind, week = key
    names = {"REG": "Regular season", "WC": "Wild Card", "DIV": "Divisional",
             "CON": "Conference", "SB": "Super Bowl"}
    return f"{season} · {names.get(kind, kind)} · Week {week}"


def lock_reason(game, now):
    """Call with fresh server time before every scheduled prediction or save."""
    state = game_state(game, now)
    if state == "Upcoming":
        return None
    if state == "Time TBA":
        return "Kickoff is unconfirmed. Scheduled predictions stay unavailable until a time is published."
    return f"{state}. Pregame predictions are locked."
