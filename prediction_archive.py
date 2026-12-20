"""Small JSON archives: pregame snapshots in, comparisons with real finals out."""

from datetime import datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
import json
import re
from uuid import uuid4

import requests

import data
import forecast
import model
import schedule


REPOSITORY = 'Saucylemons7703/nfl-game-predictor'
HISTORY_BRANCH = 'prediction-history'
RECORDING_WINDOW = timedelta(hours=24)
SAVE_BUFFER = timedelta(minutes=2)


def utc(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Archive timestamps must include a time zone.')
    return parsed.astimezone(timezone.utc)


def empty_document(season):
    return {'schema_version': 1, 'season': season, 'predictions': {}}


def validate(document, season):
    """Reject corrupt, late or scenario records instead of grading them."""
    if (not isinstance(document, dict) or document.get('schema_version') != 1 or document.get('season') != season
            or not isinstance(document.get('predictions'), dict)):
        raise ValueError('Unrecognized prediction archive.')
    for game_id, record in document['predictions'].items():
        try:
            game, inputs, prediction = record['game'], record['inputs'], record['prediction']
            if (not re.fullmatch(r'\d{4}_\d{2}_[A-Z0-9]{2,3}_[A-Z0-9]{2,3}', game_id)
                    or game['game_id'] != game_id or game['season'] != season
                    or record['kind'] != 'default' or inputs['window'] != 0
                    or inputs['scenario'] is not False or inputs['impacts'] != [0.0] * 4
                    or inputs['home_side'] not in ('second', 'neutral')
                    or not isinstance(inputs['conditions'], dict) or not isinstance(inputs['weather_label'], str)
                    or not isinstance(inputs['profiles'], list) or len(inputs['profiles']) != 2
                    or game['game_type'] not in ('REG', 'WC', 'DIV', 'CON', 'SB')
                    or not isinstance(game['week'], int) or game['week'] < 1
                    or game['away_team'] == game['home_team']
                    or game_id != f"{season}_{game['week']:02d}_{game['away_team']}_{game['home_team']}"
                    or not re.fullmatch(r'[0-9a-f]{40}', record['model_version'])
                    or utc(record['saved_at']) >= utc(game['kickoff'])):
                raise ValueError('Not a valid pregame default snapshot.')
            for name in ('first_score', 'second_score', 'first_probability'):
                value = prediction[name]
                if not isinstance(value, (int, float)) or isinstance(value, bool) or not isfinite(value) or value < 0:
                    raise ValueError('Invalid prediction value.')
            if prediction['first_probability'] > 1:
                raise ValueError('Invalid win probability.')
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError('Incomplete prediction record.') from error
    return document


def eligible(game, existing, now):
    if schedule.lock_reason(game, now) or not SAVE_BUFFER < game['kickoff'] - now <= RECORDING_WINDOW:
        return False
    # Scores in a future-dated source row cannot be used to reconstruct a prediction.
    if data.text(game.get('away_score')) or data.text(game.get('home_score')):
        return False
    # Even a later reschedule cannot unlock an already-locked original snapshot.
    return not existing or utc(existing['game']['kickoff']) - now > SAVE_BUFFER


def make_record(game, games, sources, version, clock):
    history = data.completed_games(games, clock())
    stats = model.stats_index(sources['stats']['rows'])
    profiles = [model.team_profile(history, stats, team, 0) for team in (game['away_team'], game['home_team'])]
    if any(profile is None for profile in profiles):
        return None
    config = forecast.default_config(game, games, sources)
    evaluation = model.evaluate(history, 0)
    prediction = forecast.calculate(profiles, config, evaluation['margin_sd'])
    saved_at = clock()
    if not eligible(game, None, saved_at):
        return None
    for feed in sources.values():
        if feed.get('fetched_at') and utc(feed['fetched_at']) > saved_at:
            raise ValueError('A source was retrieved after the prediction timestamp.')
    if config['forecast'] and utc(config['forecast']['fetched_at']) > saved_at:
        raise ValueError('Weather was retrieved after the prediction timestamp.')
    return {'kind': 'default', 'saved_at': saved_at.isoformat(), 'model_version': version,
        'game': {name: game[name] for name in ('game_id', 'season', 'game_type', 'week', 'away_team', 'home_team')}
            | {'kickoff': game['kickoff'].isoformat()},
        'prediction': prediction,
        'inputs': {'window': 0, 'scenario': False, 'impacts': [0.0] * 4,
            'home_side': config['home_side'], 'conditions': config['conditions'],
            'weather_label': config['weather_label'], 'forecast': config['forecast'],
            'venue': {name: config['venue'][name] for name in ('id', 'name', 'indoor')},
            'unavailable': sorted(config['unavailable']), 'profiles': profiles},
        'sources': {name: {field: feed.get(field) for field in ('url', 'fetched_at', 'updated_at', 'error')}
                    for name, feed in sources.items()}}


def record(archive_dir, version, sources=None, clock=None):
    """Only the scheduled script calls this; the public app never writes records."""
    if not re.fullmatch(r'[0-9a-f]{40}', version):
        raise ValueError('Provide the actual 40-character model commit ID.')
    clock = clock or data.now_utc
    season = data.current_season(clock())
    path = Path(archive_dir) / 'predictions' / f'{season}.json'
    original = validate(json.loads(path.read_text()), season) if path.exists() else empty_document(season)
    sources = sources if sources is not None else data.load_sources(season)
    games = data.season_games(sources['games']['rows'], season)
    updates = {}
    for game in games:
        if eligible(game, original['predictions'].get(game['game_id']), clock()):
            candidate = make_record(game, games, sources, version, clock)
            if candidate:
                updates[game['game_id']] = candidate
    lookup = {game['game_id']: game for game in games}
    updates = {gid: item for gid, item in updates.items()
               if eligible(lookup[gid], original['predictions'].get(gid), clock())
               and (gid not in original['predictions'] or
                    utc(item['saved_at']) > utc(original['predictions'][gid]['saved_at']))}
    if not updates:
        return 0
    document = {**original, 'predictions': original['predictions'] | updates}
    encoded = json.dumps(validate(document, season), indent=2, sort_keys=True, allow_nan=False) + '\n'
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.' + uuid4().hex + '.tmp')
    try:
        temporary.write_text(encoded)
        # A slow download or write must not create a post-kickoff prediction.
        if any(not eligible(lookup[gid], original['predictions'].get(gid), clock()) for gid in updates):
            return 0
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return len(updates)


def read_public(season):
    url = f'https://raw.githubusercontent.com/{REPOSITORY}/{HISTORY_BRANCH}/predictions/{int(season)}.json'
    try:
        response = requests.get(url, timeout=15)
        if response.status_code == 404:
            return {'document': empty_document(season), 'found': False, 'error': None}
        response.raise_for_status()
        document = validate(response.json(), season)
        return {'document': document, 'found': True, 'error': None, 'fetched_at': data.now_utc().isoformat()}
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        return {'document': None, 'found': False, 'error': 'The prediction archive could not be verified. Results are unavailable right now.'}


def compare(games, records, now):
    rows = []
    for game in games:
        state = schedule.game_state(game, now)
        saved = records.get(game['game_id'])
        row = {'game': game, 'saved': saved, 'state': state,
               'status': 'Not recorded' if state == 'Final' else state,
               'correct': None, 'score_error': None, 'total_error': None}
        final_ok = state == 'Final' and all(isinstance(game[side], (int, float)) and not isinstance(game[side], bool)
            and isfinite(game[side]) and game[side] >= 0 and float(game[side]).is_integer()
            for side in ('away_score', 'home_score'))
        if final_ok and game['away_score'] == game['home_score'] and game['game_type'] != 'REG':
            final_ok = False
        if state == 'Final' and not final_ok:
            row['status'] = 'Final score unconfirmed'
        row['final_valid'] = final_ok
        if saved:
            old = saved['game']
            matches = all(old[key] == game[key] for key in ('away_team', 'home_team', 'season', 'game_type', 'week'))
            if not matches or not game.get('kickoff') or utc(old['kickoff']) != game['kickoff']:
                row['status'] = 'Schedule changed · excluded'
            elif final_ok:
                a, h = game['away_score'], game['home_score']
                p = saved['prediction']
                row['score_error'] = (abs(p['first_score'] - a) + abs(p['second_score'] - h)) / 2
                row['total_error'] = abs(p['first_score'] + p['second_score'] - a - h)
                if a == h:
                    row['status'] = 'Tie · winner metric excluded'
                elif p['first_probability'] == 0.5:
                    row['status'] = 'No winner pick · excluded'
                else:
                    row['correct'] = (p['first_probability'] > 0.5) == (a > h)
                    row['status'] = 'Correct pick' if row['correct'] else 'Missed pick'
        rows.append(row)
    return rows


def summary(rows):
    decisions = [row['correct'] for row in rows if row['correct'] is not None]
    scored = [row for row in rows if row['score_error'] is not None]
    return {'accuracy': sum(decisions) / len(decisions) if decisions else None,
            'decisions': len(decisions), 'recorded_finals': len(scored),
            'finals': sum(row['state'] == 'Final' for row in rows),
            'score_mae': sum(row['score_error'] for row in scored) / len(scored) if scored else None,
            'total_mae': sum(row['total_error'] for row in scored) / len(scored) if scored else None}
