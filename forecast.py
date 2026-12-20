"""Shared default conditions and scoring for the website and scheduled recorder."""

import data
import model


def venue_info(game, games, home, stadiums):
    if game:
        venue = game
    else:
        home_games = [row for row in games if row['home_team'] == home and row.get('location') != 'Neutral']
        venue = home_games[-1] if home_games else {}
    venue_id = data.text(venue.get('stadium_id'))
    stadium = next((row for row in stadiums if data.text(row.get('stadium_id')) == venue_id), {})
    roof = data.text(venue.get('roof')).lower()
    if roof in ('dome', 'closed'):
        indoor = True
    elif roof in ('outdoors', 'open'):
        indoor = False
    elif data.text(stadium.get('roof_type')).lower() in ('dome', 'indoors', 'indoor', 'closed'):
        indoor = True
    else:
        indoor = None
    return {'id': venue_id, 'name': data.text(venue.get('stadium'), 'Venue unavailable'),
            'stadium': stadium, 'indoor': indoor}


def actual_conditions(game, venue, fetch_forecast=None):
    if venue['indoor'] is True:
        return {'indoor': True}, 'Indoor · weather has no effect', None
    if game and game.get('kickoff') and game['kickoff'] <= data.now_utc():
        return {}, 'Game started · pregame forecast locked', None
    if venue['indoor'] is None:
        return {}, 'Roof status unconfirmed · weather adjustment unavailable', None
    if game and game.get('kickoff') and venue['stadium']:
        try:
            weather = (fetch_forecast or data.forecast_for_game)(venue['stadium'], game['kickoff'])
            conditions = {name: weather[name] for name in ('temperature', 'wind', 'precipitation')}
            conditions['indoor'] = False
            label = f"{weather['temperature']}°F · {weather['wind']} mph · {weather['precipitation']}"
            return conditions, label, weather
        except Exception:
            pass
    return {'indoor': False}, 'Kickoff forecast unavailable · base estimate', None


def reported_out(sources, team, season, week):
    report = data.report_for_team(sources['injuries']['rows'], team, season, week)
    return {pid for pid, row in report.items() if data.text(row.get('report_status')).lower() == 'out'}


def default_config(game, games, sources):
    venue = venue_info(game, games, game['home_team'], sources['stadiums']['rows'])
    conditions, label, weather = actual_conditions(game, venue)
    unavailable = set()
    for team in (game['away_team'], game['home_team']):
        unavailable |= reported_out(sources, team, game['season'], game['week'])
    return {'window': 0, 'window_label': 'Season to date', 'scenario': False,
            'home_side': 'neutral' if game.get('location') == 'Neutral' else 'second',
            'conditions': conditions, 'weather_label': label, 'forecast': weather,
            'venue': venue, 'unavailable': unavailable, 'impacts': [0.0] * 4}


def calculate(profiles, config, margin_sd):
    away_offense, away_defense, home_offense, home_defense = config['impacts']
    return model.predict(*profiles, config['home_side'], config['conditions'],
        away_offense, home_offense, margin_sd, away_defense, home_defense)
