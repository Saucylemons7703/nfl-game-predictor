"""The Odds API adapter. Credentials and HTTP requests stay on the server."""

from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
import os
import re
from math import isfinite
from threading import Lock
import time

import requests

import data


BASE = "https://api.the-odds-api.com/v4/sports/americanfootball_nfl"
BOOKS = {"PrizePicks": "prizepicks", "DraftKings": "draftkings", "FanDuel": "fanduel"}
MARKETS = {
    "Passing yards": ("player_pass_yds", "passing_yards", "yards"),
    "Rushing yards": ("player_rush_yds", "rushing_yards", "yards"),
    "Receiving yards": ("player_reception_yds", "receiving_yards", "yards"),
    "Receptions": ("player_receptions", "receptions", "count"),
    "Passing TDs": ("player_pass_tds", "passing_tds", "count"),
    "Rush attempts": ("player_rush_attempts", "carries", "count"),
    "Game total": ("totals", None, "score"),
}
_request_lock = Lock()
_backoff_until = 0.0
_quota = {}


def quota_snapshot():
    with _request_lock:
        return _quota.copy()


def monthly_credit_limit():
    """Owner setting; free-plan default leaves 100 of 500 credits in reserve."""
    try:
        return max(0, int(os.environ.get('ODDS_MONTHLY_CREDIT_LIMIT', '400')))
    except ValueError:
        return 400


def credit_status(quota, now):
    """Provider counts are a dated snapshot; reset day has no promised timezone."""
    reset = date(now.year + (now.month == 12), now.month % 12 + 1, 1)
    if now.day == 1:
        reset = now.date()  # Today is reset day; don't invent an exact reset hour.
    result = {'used': None, 'api_remaining': None, 'site_remaining': None,
              'checked_at': None, 'reset_date': reset, 'reset_days': (reset - now.date()).days}
    try:
        checked = datetime.fromisoformat(quota['checked_at'])
        used, remaining = quota['used'], quota['remaining']
        current_month = now.astimezone(timezone.utc).strftime('%Y-%m')
        if (checked.tzinfo is None or checked > now or
                checked.astimezone(timezone.utc).strftime('%Y-%m') != current_month or
                not isinstance(used, int) or not isinstance(remaining, int) or min(used, remaining) < 0):
            return result
    except (KeyError, TypeError, ValueError):
        return result
    result.update(used=used, api_remaining=remaining,
        site_remaining=max(0, min(remaining, monthly_credit_limit() - used)), checked_at=checked.isoformat())
    return result


def request(path, params, api_key):
    """No automatic retries or raw provider errors that could expose credentials."""
    global _backoff_until
    with _request_lock:
        if time.monotonic() < _backoff_until:
            return {"error": "The provider asked us to wait. Please try again later."}
        # Event discovery is free and can observe a new monthly quota after reset.
        if path != '/events':
            if credit_status(_quota, data.now_utc())['used'] is None:
                return {"error": "Odds usage could not be verified. Check event discovery before loading paid markets."}
            if _quota['used'] >= monthly_credit_limit():
                return {"error": "The site's monthly odds credit limit has been reached. Team predictions remain available."}
            if _quota.get("remaining") == 0:
                return {"error": "The provider reports no credits remaining. Try again after your quota resets."}
        try:
            response = requests.get(BASE + path, params=params, timeout=15,
                                    headers={"x-api-key": api_key}, allow_redirects=False)
            reported = {}
            for header, label in (("x-requests-remaining", "remaining"),
                                  ("x-requests-used", "used"), ("x-requests-last", "last")):
                value = response.headers.get(header)
                if value is not None:
                    try:
                        parsed = int(value)
                        if parsed >= 0:
                            reported[label] = parsed
                    except ValueError:
                        pass
            if 'used' in reported and 'remaining' in reported:
                _quota.update(reported, checked_at=data.now_utc().isoformat())
            if response.status_code == 429:
                retry = response.headers.get("Retry-After", "60")
                try:
                    delay = max(60, int(retry))
                except ValueError:
                    try:
                        delay = max(60, (parsedate_to_datetime(retry) - data.now_utc()).total_seconds())
                    except (ValueError, TypeError):
                        delay = 60
                _backoff_until = time.monotonic() + delay
                return {"error": "The provider rate limit was reached. Requests are paused for its retry period."}
            errors = {401: "The server's odds key was not accepted.",
                      402: "The provider's credit allowance is exhausted.",
                      403: "This market or bookmaker may require a different plan.",
                      404: "The provider no longer lists this event."}
            if response.status_code != 200:
                return {"error": errors.get(response.status_code, "The odds provider is temporarily unavailable.")}
            payload = response.json()
            expected_type = list if path == "/events" else dict
            if not isinstance(payload, expected_type):
                return {"error": "The provider returned an unexpected response. Lines are unavailable."}
            return {"data": payload, "fetched_at": data.now_utc().isoformat(), "error": None}
        except (requests.RequestException, ValueError):
            return {"error": "The odds provider could not be reached. No demonstration lines were substituted."}


def read_key():
    return os.environ.get("ODDS_API_KEY", "").strip()


def normalized_name(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def match_event(events, game, teams):
    home = normalized_name(teams.get(game["home_team"], {}).get("team_name", ""))
    away = normalized_name(teams.get(game["away_team"], {}).get("team_name", ""))
    matches = []
    for event in events:
        if normalized_name(event.get("home_team")) != home or normalized_name(event.get("away_team")) != away:
            continue
        try:
            start = datetime.fromisoformat(event["commence_time"].replace("Z", "+00:00"))
            if game.get("kickoff") and abs((start - game["kickoff"]).total_seconds()) <= 60:
                matches.append(event)
        except (KeyError, ValueError, TypeError):
            continue
    return matches[0] if len(matches) == 1 else None


def quotes_from_event(event, market_key, book_key):
    quotes = {}
    for book in event.get("bookmakers", []):
        if book.get("key") != book_key:
            continue
        for market in book.get("markets", []):
            if market.get("key") != market_key:
                continue
            for outcome in market.get("outcomes", []):
                side = outcome.get("name")
                line = outcome.get("point")
                person = outcome.get("description", "Game total" if market_key == "totals" else "")
                if side not in ("Over", "Under") or not person or not isinstance(line, (int, float)) or not isfinite(line):
                    continue
                key = (person, float(line))
                if key not in quotes:
                    quotes[key] = {"event_id": event.get("id"), "player": person,
                        "market": market_key, "book": book.get("title", book_key),
                        "book_key": book_key, "line": float(line), "prices": {},
                        "source_ids": {}, "updated_at": market.get("last_update"),
                        "commence_time": event.get("commence_time")}
                quotes[key]["prices"][side] = outcome.get("price")
                quotes[key]["source_ids"][side] = outcome.get("sid")
    return list(quotes.values())
