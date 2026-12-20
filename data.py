"""Download current NFL data. The prediction math lives in model.py."""

from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from io import StringIO
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4
from urllib.parse import urlencode, urlparse
from zoneinfo import ZoneInfo

import pandas as pd
import requests


EASTERN = ZoneInfo("America/New_York")
RELEASE = "https://github.com/nflverse/nflverse-data/releases/download"
FEED_CACHE = Path(__file__).with_name(".cache") / "feeds"
FEED_CACHE_SECONDS = 900


def now_utc():
    return datetime.now(timezone.utc)


def current_season(now):
    """January/February games belong to the previous fall's NFL season."""
    today = now.astimezone(EASTERN).date()
    return today.year - 1 if today.month <= 2 else today.year


def text(value, default=""):
    if value is None or pd.isna(value):
        return default
    return str(value)


def team_code(value):
    code = text(value).upper()
    return {"LAR": "LA", "WSH": "WAS"}.get(code, code)


def fetch_csv(url, columns=None):
    # Public CSV snapshots survive a local server restart, within the same TTL.
    # Authenticated odds responses and credentials never enter this disk cache.
    identity = url + "|" + ",".join(columns or [])
    cache_path = FEED_CACHE / (sha256(identity.encode()).hexdigest()[:24] + ".json")
    try:
        cached = json.loads(cache_path.read_text())
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(cached["fetched_at"])).total_seconds()
        if 0 <= age < FEED_CACHE_SECONDS and cached.get("url") == url:
            return cached
    except (OSError, ValueError, KeyError, TypeError):
        pass
    response = requests.get(url, timeout=20, headers={"User-Agent": "NFLGamePredictor/0.1"})
    response.raise_for_status()
    usecols = (lambda name: name in columns) if columns else None
    rows = pd.read_csv(StringIO(response.text), usecols=usecols).to_dict("records")
    modified = response.headers.get("Last-Modified")
    if modified:
        modified = parsedate_to_datetime(modified).isoformat()
    result = {
        "rows": rows,
        "url": url,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": modified,
        "error": None,
    }
    temporary = cache_path.with_suffix("." + uuid4().hex + ".tmp")
    try:
        FEED_CACHE.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(result))
        temporary.replace(cache_path)
        # Bound storage when different seasons or column subsets are requested.
        files = sorted(FEED_CACHE.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
        for path in files[24:]:
            path.unlink(missing_ok=True)
    except OSError:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
    return result


def fetch_optional(url, columns=None):
    try:
        return fetch_csv(url, columns)
    except (requests.RequestException, ValueError, pd.errors.ParserError) as error:
        return {"rows": [], "url": url, "error": str(error), "updated_at": None}


def load_sources(season):
    urls = {
        "games": f"{RELEASE}/schedules/games.csv",
        "teams": "https://raw.githubusercontent.com/nflverse/nflverse-pbp/master/teams_colors_logos.csv",
        "stats": f"{RELEASE}/stats_team/stats_team_week_{season}.csv",
        "rosters": f"{RELEASE}/rosters/roster_{season}.csv",
        "injuries": f"{RELEASE}/injuries/injuries_{season}.csv",
        "players": f"{RELEASE}/stats_player/stats_player_reg_{season}.csv",
        "stadiums": "https://raw.githubusercontent.com/greerreNFL/Stadiums/main/data/stadiums.csv",
    }
    # Download independent files together so opening the website is faster.
    with ThreadPoolExecutor(max_workers=7) as pool:
        results = list(pool.map(fetch_optional, urls.values()))
    sources = dict(zip(urls, results))
    if sources["games"]["error"]:
        raise RuntimeError("The schedule feed could not be reached. Please try again shortly.")
    return sources


def kickoff(game):
    day = text(game.get("gameday"))
    time = text(game.get("gametime"))
    if not day or not time:
        return None
    try:
        # The schedule's kickoff times are US Eastern, including daylight saving.
        local = datetime.fromisoformat(f"{day}T{time}").replace(tzinfo=EASTERN)
        return local.astimezone(timezone.utc)
    except ValueError:
        return None


def season_games(rows, season):
    games = []
    for original in rows:
        if original.get("season") != season or original.get("game_type") == "PRE":
            continue
        game = original.copy()
        game["home_team"] = team_code(game.get("home_team"))
        game["away_team"] = team_code(game.get("away_team"))
        game["kickoff"] = kickoff(game)
        if game["home_team"] and game["away_team"]:
            games.append(game)
    # An unknown time stays unknown. The date is used only to order the board.
    return sorted(games, key=lambda game: (text(game.get("gameday")), text(game.get("gametime"))))


def completed_games(games, now):
    completed = []
    for game in games:
        if text(game.get("status")).lower() in ("live", "in_progress", "postponed", "cancelled", "canceled"):
            continue
        if game["kickoff"] is None or game["kickoff"] >= now:
            continue
        if pd.isna(game.get("home_score")) or pd.isna(game.get("away_score")):
            continue
        completed.append(game)
    return completed


def upcoming_games(games, now):
    upcoming = []
    for game in games:
        if game["kickoff"] is None or game["kickoff"] <= now:
            continue
        if not pd.isna(game.get("home_score")) or not pd.isna(game.get("away_score")):
            continue
        upcoming.append(game)
    return upcoming


def fetch_logo(url):
    """Download the image on the server; the browser receives image bytes only."""
    image_hosts = {"a.espncdn.com", "static.www.nfl.com", "static.clubs.nfl.com"}
    if urlparse(url).scheme != "https" or urlparse(url).hostname not in image_hosts:
        return ""
    try:
        response = requests.get(url, timeout=8, allow_redirects=False)
        response.raise_for_status()
        mime = response.headers.get("Content-Type", "").split(";")[0]
        if mime not in ("image/png", "image/jpeg", "image/webp", "image/avif") or len(response.content) > 1_000_000:
            return ""
        encoded = b64encode(response.content).decode("ascii")
        return f"data:{mime};base64,{encoded}"
    except requests.RequestException:
        return ""


def load_logos(urls):
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip(urls, pool.map(fetch_logo, urls)))


def roster_for_team(rows, team, season):
    players = {}
    for row in rows:
        if row.get("season") != season or team_code(row.get("team")) != team:
            continue
        if row.get("status") not in ("ACT", "RES", "INA", "DEV", "EXE"):
            continue
        player_id = text(row.get("gsis_id"), text(row.get("full_name")))
        if player_id:
            players[player_id] = row
    return sorted(players.values(), key=lambda player: text(player.get("full_name")))


def report_for_team(rows, team, season, week):
    report = {}
    for row in rows:
        if row.get("season") != season or row.get("week") != week:
            continue
        if team_code(row.get("team")) == team:
            player_id = text(row.get("gsis_id"), text(row.get("full_name")))
            report[player_id] = row
    return report


def forecast_for_game(stadium, game_time):
    """Get the nearest forecast hour. Never substitute today's weather for kickoff."""
    lat, lon = stadium.get("lat"), stadium.get("lon")
    if pd.isna(lat) or pd.isna(lon):
        raise ValueError("Coordinates are unavailable for this stadium.")
    query = urlencode({
        "latitude": lat, "longitude": lon,
        "hourly": "temperature_2m,wind_speed_10m,precipitation,snowfall",
        "temperature_unit": "fahrenheit", "wind_speed_unit": "mph",
        "timezone": "UTC", "forecast_days": 16,
    })
    response = requests.get(f"https://api.open-meteo.com/v1/forecast?{query}", timeout=12)
    response.raise_for_status()
    hours = response.json()["hourly"]
    target = game_time.astimezone(timezone.utc).replace(tzinfo=None)
    times = [datetime.fromisoformat(value) for value in hours["time"]]
    index = min(range(len(times)), key=lambda i: abs((times[i] - target).total_seconds()))
    if abs((times[index] - target).total_seconds()) > 3600:
        raise ValueError("This kickoff is outside the available forecast window.")
    temperature = hours["temperature_2m"][index]
    wind = hours["wind_speed_10m"][index]
    rain = hours["precipitation"][index]
    snow = hours["snowfall"][index]
    if any(value is None for value in (temperature, wind, rain, snow)):
        raise ValueError("The forecast is missing a required value.")
    return {
        "temperature": round(temperature), "wind": round(wind),
        "precipitation": "Snow" if snow > 0 else "Rain" if rain > 0.1 else "Dry",
        "forecast_hour": times[index].replace(tzinfo=timezone.utc).isoformat(),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
