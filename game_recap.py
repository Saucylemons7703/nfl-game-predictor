"""Actual box-score helpers. These functions never calculate predictions."""

from math import isfinite

import data


PLAYER_COLUMNS = ['player_id', 'player_display_name', 'position', 'position_group', 'headshot_url',
    'season', 'season_type', 'week', 'game_id', 'team', 'completions', 'attempts', 'passing_yards',
    'passing_tds', 'passing_interceptions', 'carries', 'rushing_yards', 'rushing_tds',
    'targets', 'receptions', 'receiving_yards', 'receiving_tds', 'fumbles_lost_total',
    'def_tackles_solo', 'def_tackles_with_assist', 'def_tackle_assists', 'def_sacks',
    'def_interceptions', 'fumble_recovery_opp', 'def_fumbles_forced', 'def_pass_defended',
    'def_tackles_for_loss', 'def_qb_hits', 'def_tds', 'def_safeties']
TEAM_COLUMNS = ['season', 'week', 'season_type', 'game_id', 'team', 'passing_yards',
    'sack_yards_lost', 'rushing_yards', 'passing_interceptions', 'fumbles_lost_total']
DEFENSIVE_POSITIONS = {'CB', 'DB', 'S', 'SAF', 'SS', 'FS', 'LB', 'ILB', 'MLB', 'OLB',
                       'DL', 'DE', 'DT', 'NT', 'EDGE'}


def number(row, field):
    value = row.get(field)
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
        return value if isfinite(value) else None
    except (TypeError, ValueError):
        return None


def total(row, fields):
    values = [number(row, field) for field in fields]
    return sum(values) if all(value is not None for value in values) else None


def display(value):
    return '—' if value is None else f'{value:,.0f}' if float(value).is_integer() else f'{value:,.1f}'


def team_stats(rows, game_id, team):
    matches = [row for row in rows if row.get('game_id') == game_id and data.team_code(row.get('team')) == team]
    row = matches[0] if len(matches) == 1 else {}
    passing = number(row, 'passing_yards')
    lost = number(row, 'sack_yards_lost')
    # nflverse currently stores sack losses as negative yards. Accept either sign.
    net_passing = passing - abs(lost) if passing is not None and lost is not None else None
    rushing = number(row, 'rushing_yards')
    yards = net_passing + rushing if net_passing is not None and rushing is not None else None
    return {'Total offense': yards, 'Net passing yards': net_passing, 'Rushing yards': rushing,
            'Turnovers': total(row, ['passing_interceptions', 'fumbles_lost_total'])}


def players_for_game(rows, game_id, team):
    people = {}
    for row in rows:
        player_id = data.text(row.get('player_id'))
        if row.get('game_id') == game_id and data.team_code(row.get('team')) == team and player_id:
            people.setdefault(player_id, []).append(row)
    # Duplicate identities are ambiguous; do not silently choose a row or double-count it.
    return [items[0] for items in people.values() if len(items) == 1]


def offense_leaders(people):
    people = [p for p in people if p.get('position') in ('QB', 'RB', 'FB', 'WR', 'TE')]
    passers = [p for p in people if (number(p, 'attempts') or 0) > 0 and number(p, 'passing_yards') is not None]
    passers.sort(key=lambda p: (-(number(p, 'passing_yards') or 0), p['player_id']))
    selected = passers[:1]
    selected_ids = {p['player_id'] for p in selected}
    others = [p for p in people if p['player_id'] not in selected_ids
              and total(p, ['rushing_yards', 'receiving_yards']) is not None
              and (total(p, ['carries', 'targets']) or 0) > 0]
    others.sort(key=lambda p: (-total(p, ['rushing_yards', 'receiving_yards']),
                              -(total(p, ['rushing_tds', 'receiving_tds']) or 0), p['player_id']))
    return (selected + others)[:3]


def tackles(person):
    return total(person, ['def_tackles_solo', 'def_tackles_with_assist', 'def_tackle_assists'])


def defense_leaders(people):
    people = [p for p in people if p.get('position') in DEFENSIVE_POSITIONS
              or p.get('position_group') in ('DL', 'LB', 'DB')]
    ranked = []
    for person in people:
        takeaways = total(person, ['def_interceptions', 'fumble_recovery_opp'])
        sacks, count = number(person, 'def_sacks'), tackles(person)
        if takeaways is None or sacks is None or count is None:
            continue
        if takeaways or sacks or count or number(person, 'def_fumbles_forced'):
            ranked.append(person)
    ranked.sort(key=lambda p: (-total(p, ['def_interceptions', 'fumble_recovery_opp']),
        -number(p, 'def_sacks'), -tackles(p), -(number(p, 'def_fumbles_forced') or 0), p['player_id']))
    return ranked[:3]


def defensive_statline(person):
    """Choose up to four real contributions; position guides the display order."""
    values = {'DEF TD': number(person, 'def_tds'), 'SAFETIES': number(person, 'def_safeties'),
        'INT': number(person, 'def_interceptions'), 'FORCED FUMBLES': number(person, 'def_fumbles_forced'),
        'FUMBLE REC': number(person, 'fumble_recovery_opp'), 'SACKS': number(person, 'def_sacks'),
        'TFL': number(person, 'def_tackles_for_loss'), 'QB HITS': number(person, 'def_qb_hits'),
        'PASSES DEF': number(person, 'def_pass_defended'), 'TACKLES': tackles(person)}
    position, group = person.get('position'), person.get('position_group')
    if group == 'DL' or position in ('DL', 'DE', 'DT', 'NT', 'EDGE'):
        role_order = ['TFL', 'QB HITS', 'TACKLES', 'PASSES DEF']
    elif group == 'DB' or position in ('CB', 'DB', 'S', 'SAF', 'SS', 'FS'):
        role_order = ['PASSES DEF', 'TACKLES', 'TFL', 'QB HITS']
    else:
        role_order = ['TACKLES', 'TFL', 'PASSES DEF', 'QB HITS']
    # A scoring play or takeaway matters for any position. No zero INT tiles
    # displace a lineman's actual contributions, and half sacks stay fractional.
    order = ['DEF TD', 'SAFETIES', 'INT', 'FORCED FUMBLES', 'FUMBLE REC', 'SACKS'] + role_order
    contributions = [(label, values[label]) for label in order
                     if values[label] is not None and values[label] > 0]
    stats = contributions[:4]
    details = [f'{display(value)} {label.lower()}' for label, value in contributions[4:]]
    # Sparse coverage stays sparse. An unavailable tackle count is a dash,
    # rather than an invented zero or unrelated stat to fill the card.
    return stats or [('TACKLES', values['TACKLES'])], details


def statline(person, side):
    """Return the relevant stat tiles and supporting contributions for this role."""
    details = []
    if side == 'Defense':
        return defensive_statline(person)
    elif person.get('position') == 'QB':
        completed, attempts = number(person, 'completions'), number(person, 'attempts')
        ratio = f'{display(completed)}/{display(attempts)}' if completed is not None and attempts is not None else None
        stats = [('CMP/ATT', ratio), ('PASS YDS', number(person, 'passing_yards')), ('PASS TD', number(person, 'passing_tds')),
                 ('INT', number(person, 'passing_interceptions'))]
        if (number(person, 'carries') or 0) > 0:
            details.append(f"{display(number(person, 'rushing_yards'))} rush yds")
        if (number(person, 'rushing_tds') or 0) > 0:
            details.append(f"{display(number(person, 'rushing_tds'))} rush TD")
        if (number(person, 'receptions') or 0) > 0:
            details.append(f"{display(number(person, 'receiving_yards'))} rec yds")
    elif person.get('position') in ('RB', 'FB'):
        stats = [('RUSH YDS', number(person, 'rushing_yards')), ('CARRIES', number(person, 'carries')),
                 ('RUSH TD', number(person, 'rushing_tds'))]
        if (number(person, 'receptions') or 0) > 0:
            details.append(f"{display(number(person, 'receptions'))} catches · {display(number(person, 'receiving_yards'))} rec yds")
        if (number(person, 'receiving_tds') or 0) > 0:
            details.append(f"{display(number(person, 'receiving_tds'))} rec TD")
    else:
        stats = [('REC YDS', number(person, 'receiving_yards')), ('CATCHES', number(person, 'receptions')),
                 ('REC TD', number(person, 'receiving_tds'))]
        if number(person, 'targets') is not None:
            details.append(f"{display(number(person, 'targets'))} targets")
        if (number(person, 'carries') or 0) > 0:
            details.append(f"{display(number(person, 'rushing_yards'))} rush yds")
    if side == 'Offense' and person.get('position') != 'QB' and (number(person, 'attempts') or 0) > 0:
        details.append(f"{display(number(person, 'passing_yards'))} pass yds")
        if (number(person, 'passing_tds') or 0) > 0:
            details.append(f"{display(number(person, 'passing_tds'))} pass TD")
    if side == 'Offense' and (number(person, 'fumbles_lost_total') or 0) > 0:
        details.append(f"{display(number(person, 'fumbles_lost_total'))} fumbles lost")
    return stats, details
