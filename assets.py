"""Small portraits and a bounded image cache. All downloads happen on the server."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from threading import Lock
from time import monotonic, time
from urllib.parse import urlparse
from uuid import uuid4

import data


_images = {}
_lock = Lock()
MAX_IMAGES = 384
IMAGE_CACHE = Path(__file__).with_name(".cache") / "images"


def cached_image(url):
    with _lock:
        cached = _images.get(url)
        if cached and cached[1] > monotonic():
            return cached[0]
    path = IMAGE_CACHE / (sha256(url.encode()).hexdigest()[:24] + ".json")
    try:
        entry = json.loads(path.read_text())
        age = time() - entry["saved_at"]
        if entry.get("url") == url and 0 <= age < entry["lifetime"]:
            with _lock:
                _images[url] = (entry["image"], monotonic() + entry["lifetime"] - age)
                while len(_images) > MAX_IMAGES:
                    _images.pop(next(iter(_images)))
            return entry["image"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def image(url):
    cached = cached_image(url)
    if cached is not None:
        return cached
    result = data.fetch_logo(url)
    # Retry missing photos soon, rather than hiding them for a whole day.
    lifetime = 86400 if result else 90
    with _lock:
        _images[url] = (result, monotonic() + lifetime)
        while len(_images) > MAX_IMAGES:
            _images.pop(next(iter(_images)))
    path = IMAGE_CACHE / (sha256(url.encode()).hexdigest()[:24] + ".json")
    temporary = path.with_suffix("." + uuid4().hex + ".tmp")
    try:
        IMAGE_CACHE.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps({"url": url, "image": result, "saved_at": time(), "lifetime": lifetime}))
        temporary.replace(path)
        files = sorted(IMAGE_CACHE.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True)
        for old in files[MAX_IMAGES:]:
            old.unlink(missing_ok=True)
    except OSError:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
    return result


def images(urls):
    urls = list(dict.fromkeys(url for url in urls if url))
    if not urls:
        return {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip(urls, pool.map(image, urls)))


def portrait_urls(person):
    urls = []
    original = data.text(person.get("headshot_url"))
    parsed = urlparse(original)
    if parsed.hostname in ("static.www.nfl.com", "static.clubs.nfl.com") and "/image/upload/" in original:
        suffix = original.split("/image/upload/", 1)[1]
        # Discard the source's full-size transformation; keep its real image ID.
        while "/" in suffix and suffix.startswith(("f_", "q_", "t_", "c_", "w_", "h_", "g_", "e_", "ar_", "r_")):
            suffix = suffix.split("/", 1)[-1]
        urls.append(original.split("/image/upload/", 1)[0]
                    + "/image/upload/c_fit,w_320,h_240,q_75,f_webp/" + suffix)
    elif original:
        urls.append(original)
    espn_id = data.text(person.get("espn_id"))
    if espn_id:
        try:
            espn_id = str(int(float(espn_id)))
            urls.append(f"https://a.espncdn.com/combiner/i?img=/i/headshots/nfl/players/full/{espn_id}.png&w=320&h=240")
        except ValueError:
            pass
    return urls


def portraits(people):
    choices = {data.text(person.get("gsis_id")): portrait_urls(person) for person in people if person}
    first = images([urls[0] for urls in choices.values() if urls])
    results = {player_id: first.get(urls[0], "") if urls else "" for player_id, urls in choices.items()}
    fallback = images([urls[1] for player_id, urls in choices.items() if not results[player_id] and len(urls) > 1])
    for player_id, urls in choices.items():
        if not results[player_id] and len(urls) > 1:
            results[player_id] = fallback.get(urls[1], "")
    return results
