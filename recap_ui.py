"""Finished-game page: final score, team box score and six player highlights."""

from concurrent.futures import ThreadPoolExecutor
from html import escape
import re

import streamlit as st

import assets
import data
import game_recap as recap
import schedule


@st.cache_data(ttl=900, max_entries=3, show_spinner=False)
def get_sources(season):
    requests = [(f'{data.RELEASE}/stats_team/stats_team_week_{season}.csv', recap.TEAM_COLUMNS),
        (f'{data.RELEASE}/stats_player/stats_player_week_{season}.csv', recap.PLAYER_COLUMNS),
        ('https://raw.githubusercontent.com/nflverse/nflverse-pbp/master/teams_colors_logos.csv', None)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        feeds = list(pool.map(lambda item: data.fetch_optional(*item), requests))
    return dict(zip(('teams', 'players', 'metadata'), feeds))


def color(team):
    value = data.text(team.get('team_color'))
    return value if re.fullmatch(r'#[0-9a-fA-F]{6}', value) else '#6b8cad'


def accent(team):
    primary = color(team)
    secondary = data.text(team.get('team_color2'))
    if re.fullmatch(r'#[0-9a-fA-F]{6}', secondary):
        primary_light = sum(int(primary[i:i+2], 16) for i in (1, 3, 5))
        secondary_light = sum(int(secondary[i:i+2], 16) for i in (1, 3, 5))
        if primary_light < 180 and secondary_light > 180:
            return secondary
    return primary


def logo(team, images, code):
    image = images.get(data.text(team.get('team_logo_espn')), '')
    if image and image.startswith('data:image/'):
        return f'<img class="team-logo" src="{image}" alt="{escape(code)} logo">'
    return f'<span class="team-monogram">{escape(code)}</span>'


def scoreboard_html(game, teams, images, zone):
    away, home = game['away_team'], game['home_team']
    a, h = int(game['away_score']), int(game['home_score'])
    first, second = teams.get(away, {}), teams.get(home, {})
    winner = f'{away if a > h else home} wins by {abs(a-h)}' if a != h else 'Overtime tie'
    final = 'FINAL / OT' if (data.text(game.get('overtime')) in ('1', '1.0', 'True') or a == h) else 'FINAL'
    kickoff = game['kickoff'].astimezone(zone).strftime('%b %d, %Y · %I:%M %p %Z')
    return f'''<section class="scoreboard recap-scoreboard" aria-label="Final score"
        style="--away:{color(first)};--home:{color(second)}">
        <div class="board-top"><span class="recap-final">● {final}</span><span>{escape(data.text(game.get('stadium'), 'Venue unavailable'))}</span></div>
        <div class="score-grid">
          <div class="team-block">{logo(first, images, away)}<h2>{escape(data.text(first.get('team_name'), away))}</h2><span class="recap-venue-label">AWAY</span></div>
          <div class="score-center"><div class="scores"><strong>{a}</strong><span>–</span><strong>{h}</strong></div><div class="score-sub">Final score</div></div>
          <div class="team-block">{logo(second, images, home)}<h2>{escape(data.text(second.get('team_name'), home))}</h2><span class="recap-venue-label">HOME</span></div>
        </div>
        <div class="recap-finish"><span>{escape(winner)}</span><span>{a+h} total points</span></div>
        <div class="board-foot">{escape(kickoff)}</div></section>'''


def team_stats_html(game, rows, teams):
    away, home = game['away_team'], game['home_team']
    first = recap.team_stats(rows, game['game_id'], away)
    second = recap.team_stats(rows, game['game_id'], home)
    lines = []
    for label in first:
        a, h = first[label], second[label]
        bar = ''
        if a is not None and h is not None:
            count = max(0, a) + max(0, h)
            portion = max(0, a) / count * 100 if count else 50
            bar = f'<div class="recap-stat-track"><span style="width:{portion:.2f}%"></span></div>' if count else ''
        lines.append(f'<div class="recap-stat-row"><div><strong>{recap.display(a)}</strong><span>{label}</span><strong>{recap.display(h)}</strong></div>{bar}</div>')
    return f'''<section class="recap-stats" aria-label="Actual team statistics" style="--away:{accent(teams.get(away, {}))};--home:{accent(teams.get(home, {}))}">
        <div class="recap-stats-head"><b>{escape(away)}</b><span>TEAM STATS</span><b>{escape(home)}</b></div>{''.join(lines)}
        <p>Total offense = net passing + rushing. Turnovers = interceptions thrown + fumbles lost.</p></section>'''


def player_card_html(person, side, portrait, team_color):
    name = data.text(person.get('player_display_name'), data.text(person.get('player_id')))
    if portrait and portrait.startswith('data:image/'):
        image = f'<img class="recap-headshot" src="{portrait}" alt="{escape(name)} portrait" decoding="async">'
    else:
        initials = ''.join(part[0] for part in name.split()[:2])
        image = f'<div class="recap-no-photo" aria-label="Portrait unavailable">{escape(initials)}</div>'
    stats, details = recap.statline(person, side)
    cells = ''.join(f'<div><strong>{escape(value if isinstance(value, str) else recap.display(value))}</strong><span>{label}</span></div>' for label, value in stats)
    grid_class = f'recap-player-stats stats-{len(stats)}'
    return f'''<article class="recap-player" style="--team:{team_color}"><div class="recap-photo">{image}</div>
        <div class="recap-player-body"><span class="recap-position">{escape(data.text(person.get('position')))}</span><h3>{escape(name)}</h3>
        <div class="{grid_class}">{cells}</div><p>{escape(' · '.join(details))}</p></div></article>'''


def leaders_html(game, players, teams, portraits, side):
    panels = []
    for code in (game['away_team'], game['home_team']):
        team = teams.get(code, {})
        people = recap.players_for_game(players, game['game_id'], code)
        selected = recap.offense_leaders(people) if side == 'Offense' else recap.defense_leaders(people)
        cards = ''.join(player_card_html(p, side, portraits.get(p['player_id'], ''), accent(team)) for p in selected)
        if len(selected) < 3:
            cards += '<p class="recap-coverage">Fewer than three player statlines are available from this game.</p>'
        panels.append(f'<section class="recap-team-leaders" aria-label="{escape(code)} {side.lower()} leaders" style="--team:{accent(team)}">'
            f'<div class="recap-team-heading"><i></i><h4>{escape(data.text(team.get("team_name"), code))}</h4><span>{escape(code)}</span></div>{cards}</section>')
    return '<div class="recap-leaders">' + ''.join(panels) + '</div>'


def render(game, zone):
    with st.spinner('Getting the game’s box score…'):
        sources = get_sources(game['season'])
    teams = {data.team_code(t.get('team_abbr')): t for t in sources['metadata']['rows']}
    codes = (game['away_team'], game['home_team'])
    images = assets.images([data.text(teams.get(code, {}).get('team_logo_espn')) for code in codes])
    st.html(f'<style>.stApp {{ --selected-away:{color(teams.get(codes[0], {}))};--selected-home:{color(teams.get(codes[1], {}))}; }}</style>')
    st.html(f'<div class="section-label">GAME RECAP <span>{escape(schedule.week_label(schedule.week_key(game)))}</span></div>')
    st.html(scoreboard_html(game, teams, images, zone))
    st.markdown('#### The game in numbers')
    st.html(team_stats_html(game, sources['teams']['rows'], teams))
    coverage = [recap.team_stats(sources['teams']['rows'], game['game_id'], code) for code in codes]
    if sources['teams'].get('error') or any(value is None for stats in coverage for value in stats.values()):
        st.info('Team stats are still updating or unavailable. The final score is shown above; missing stats stay blank.')
    st.markdown('#### Game leaders')
    st.caption('Three players per team · full-game statistics, including overtime')
    side = st.segmented_control('Player highlights', ['Offense', 'Defense'], default='Offense', key='recap_side') or 'Offense'
    people = []
    for code in codes:
        rows = recap.players_for_game(sources['players']['rows'], game['game_id'], code)
        people += recap.offense_leaders(rows) if side == 'Offense' else recap.defense_leaders(rows)
    portraits = assets.portraits([{**p, 'gsis_id': p['player_id']} for p in people])
    st.html(leaders_html(game, sources['players']['rows'], teams, portraits, side))
    if sources['players'].get('error'):
        st.info('Player stats are still updating or unavailable. Try again after the source updates.')
    with st.expander('How highlights are selected & data sources'):
        st.write('Offense: the leading passer, then two other players with the most combined rushing and receiving yards. '
                 'Defense: interceptions plus opponent fumble recoveries, then sacks, then combined tackles. '
                 'These are simple highlight rules, not player grades. The team listed in this game is used, including players who have since changed teams.')
        st.write('Defensive cards emphasize scoring plays, takeaways, forced fumbles and sacks, then use position to order the remaining contributions. '
                 'Linemen emphasize tackles for loss and QB hits; defensive backs emphasize passes defended; linebackers emphasize tackles. '
                 'Up to four nonzero stats are highlighted, with other contributions below. Fewer reported contributions means fewer stat tiles.')
        st.caption('Net passing subtracts sack losses. Combined tackles include solo, shared and assisted tackle credits. '
                   'INT = interceptions, TFL = tackles for loss, DEF TD = defensive touchdowns, '
                   'FUMBLE REC = opponent fumble recoveries, PASSES DEF = passes defended. '
                   'Zero means a reported zero; a dash means unavailable. Stats can be corrected after the game.')
        for name, feed in sources.items():
            st.write(f'{name.title()}: {feed.get("url", "Source unavailable")}')
            st.caption('Retrieved: ' + data.text(feed.get('fetched_at'), 'Unavailable'))
    st.caption('Box score: nflverse · detailed stats may update after the final score · no Odds API credits used')
