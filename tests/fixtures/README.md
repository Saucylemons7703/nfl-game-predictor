# Real source snapshots

These CSV subsets were copied on 19 December 2026 from the project's downloaded
nflverse release files. They are fixed test inputs, never a fallback for the app.
Original column values are preserved; irrelevant columns and rows were removed.
The interface clock is fixed to 19 December 2026 at 12:00 UTC for repeatable tests.
Missing-time and outage tests deliberately remove fields or simulate transport
errors. They do not invent NFL statistics or betting lines.

| File | Original URL | Subset |
| --- | --- | --- |
| games.csv | https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv | 2026 season |
| teams.csv | https://raw.githubusercontent.com/nflverse/nflverse-pbp/master/teams_colors_logos.csv | Names, colors and logo URLs |
| team_stats.csv | https://github.com/nflverse/nflverse-data/releases/download/stats_team/stats_team_week_2026.csv | Selected stat fields for 2026 |
| rosters.csv | https://github.com/nflverse/nflverse-data/releases/download/rosters/roster_2026.csv | BUF QB/LB/WR/RB/TE |
| injuries.csv | https://github.com/nflverse/nflverse-data/releases/download/injuries/injuries_2026.csv | BUF Week 15 |
| player_weekly.csv | https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_2026.csv | BUF offensive players; source modified 18 December 2026 at 10:02:41 UTC |

Other original download modification headers were not retained. These snapshots
do not claim to be live or complete feeds. Tests do not need internet access.

`odds_documentation.json` contains a factual subset of The Odds API's official
event-odds response example (ATL/ARI, 1 January 2023; DraftKings passing TDs):
https://the-odds-api.com/liveapi/guides/v4/#get-event-odds
It retains that example's American prices. Production requests ask for decimal
prices. This fixture tests parsing and stale-line rejection only, and is never
displayed by the app as a current market.

`portrait.json` is a real Josh Allen portrait, retrieved 19 December 2026 from
the NFL CDN using the image ID in the source roster's `headshot_url`. The JSON
records the original and resized source URLs, GSIS ID and ESPN ID. It tests
image size, verified source matching and cache behavior without network calls.
It is a test fixture only, never a fallback portrait for other players.

`defensive_rosters.csv` and `defensive_snaps.csv` are BUF/KC subsets downloaded
19 December 2026 from these current-season sources, preserving original values:

- https://github.com/nflverse/nflverse-data/releases/download/rosters/roster_2026.csv
  (source modified 19 December 2026, 07:02:45 UTC).
- https://github.com/nflverse/nflverse-data/releases/download/snap_counts/snap_counts_2026.csv
  (source modified 18 December 2026, 12:01:03 UTC).

They retain GSIS/PFR identity links, current roster status, position and defensive
snap percentages. Tests mark real defenders unavailable as explicit hypothetical
lineup overrides; they do not assert those players are actually injured. Coverage
outages remove source rows without inventing replacement stats.
