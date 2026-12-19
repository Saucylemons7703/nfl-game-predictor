# NFL Game Predictor

A Python website for exploring current-season NFL matchups. Pick an upcoming game or create any head-to-head matchup, review team form, adjust the venue, weather and lineups, and explore estimated scores and win probabilities.

This is an educational first model with measured historical results. Its accuracy is a work in progress. Scenario adjustments are assumptions that users can inspect and edit.

## Open on your Mac

In the project folder, double-click **start.command**. It creates a local Python
environment and installs requirements on the first run, then opens the website
in your default browser. Keep its Terminal window open while using the app.
Press **Control+C** there to stop the server. You do not need to copy a URL.

To get this update in your existing clone, use macOS Terminal once:

```bash
cd ~/Documents/nfl-predictor-app
git pull --ff-only
bash start.command
```

Subsequent launches can use the file directly. This launcher is for developing
on your Mac. Other users should eventually open a hosted site; deployment has
not been configured in this milestone. GitHub stores the code; GitHub Pages
cannot run the Python backend or protect its API key.

## Connect real player lines (free plan)

1. Create a free key at [The Odds API](https://the-odds-api.com/).
2. In VS Code, create `.streamlit/secrets.toml` inside this project. Save the key
   there as the value of `ODDS_API_KEY`, using TOML's quoted-string syntax.
   Alternatively set `ODDS_API_KEY` as a server environment variable.
3. Restart the app. In **Player Lines**, select a category and book, then click
   **Load lines**. A missing key leaves lines explicitly unavailable.

The ignored local file uses this format; replace the quoted instruction with
your own key inside VS Code, keeping the quotes:

```toml
ODDS_API_KEY = "paste-your-free-key-here"
```

The secret file is ignored by Git. Never paste your key into chat, a source file,
the README, or an issue. On a future host, use that platform's secret settings.
Do not put it in a GitHub Pages frontend.

Only the requested game/category/book is loaded. Event discovery is free; a
returned stat market for one book normally costs one credit, regardless of the
number of players. Identical requests share a 15-minute server cache, including
across browser sessions in the same server process. Recalculating weather or
lineup scenarios does not fetch odds. No automatic odds polling is enabled.
Provider rate limits pause requests for the specified retry period. The page
shows provider-reported credits used/remaining and individual market update
times. Quotes are marked stale after 15 minutes since retrieval, or 30 minutes
since the reported market update; stale quotes cannot be saved as new leans.

Published pricing checked 19 December 2026: free **500 credits/month**; the next
plan is **$30/month for 20,000 credits**. An estimate, assuming four full weeks,
16 games/week and six markets/game: one fetch each costs **384 credits**; two
fetches cost **768**. Adding the seventh category (game totals) makes a single
full-board pass **448 credits** for that month. Actual usage depends on markets
returned, requests after cache expiry, different books, and other uses of the
same key. Separate app replicas/restarts have separate caches. Free access is
appropriate for development; regular public use may need a paid allowance.

Sources: [usage costs](https://the-odds-api.com/liveapi/guides/v4/#get-event-odds),
[plans](https://the-odds-api.com/), and
[book coverage](https://the-odds-api.com/sports-odds-data/bookmaker-apis.html).
PrizePicks is listed by the provider, but particular NFL markets must be checked
with your account. Its indicative prices are not used for value calculations.

## Run in your existing GitHub Codespace

```bash
git pull --ff-only
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

Choose **Open in Browser** when Codespaces offers port 8501. If the notification does not appear, open the **Ports** panel and use the globe beside port 8501. The terminal starts the server; all matchup choices and settings are in the website.

Your earlier `main.py` exercise can remain in the Codespace. This application starts from `app.py`.

## What's in this version

- Current-season data selected automatically, including the January/February season-year crossover.
- A full NFL-week board, including Thursday through Monday and finished games.
  Automatic selection advances only after reported results finish a slate;
  you can browse other weeks manually. Missing results keep a week pending.
  Missing kickoff times stay TBA. Same-team custom matchups are prevented.
- Kickoffs display in the browser's detected IANA timezone, with a manual
  override. UTC is clearly labeled if browser timezone detection is unavailable.
- Scheduled predictions and saved session leans lock at kickoff using fresh
  server-time checks. Finished games remain visible. A custom scenario is
  explicitly unscheduled and does not alter a locked pregame snapshot.
- Server-fetched team logos, real team colors, records, recent form, a scoreboard,
  a team-colored win-chance bar, and projected team yards and turnovers.
- Player Lines: source-provided headshots, category controls, real book lines,
  model Over/Under/No clear edge leans, and personal More/Less session picks.
  Initial categories are passing/rushing/receiving yards, receptions, passing
  TDs, rush attempts and game totals. Other markets are not implemented yet.
- A stadium selector, separate home-field setting, indoor/outdoor switch, and editable weather conditions.
- Kickoff-hour Open-Meteo forecasts when stadium coordinates and a forecast are available. Missing forecasts are explicitly labeled as manual scenarios; today's weather is never silently used for a later kickoff.
- Current roster selections and the injury report for the selected matchup's week. Older reports are not substituted. Listed Out players appear in the selections, but optional lineup scoring adjustments are off until the user applies them.
- 10,000 simulated margins, using a fixed random seed so comparisons are reproducible.
- A current-season **Model Results** tab comparing the base model with always picking the home team.
- Separate source-update and fetch timestamps and explicit unavailable feeds.
  The screen checks its clock every minute; schedule/stat caches expire after
  15 minutes. Check updates respects the cache and cannot force unlimited
  provider calls. These are snapshots, not live play-by-play updates. Without
  a verified game-status feed, a passed kickoff says Locked/awaiting result;
  it never fabricates a live indicator. Explicit status flags are honored when
  supplied, but nflverse schedules do not provide every cancellation/status flag.

## Read the code in this order

| File | Responsibility |
| --- | --- |
| `model.py` | Team summaries, score estimates, win probabilities, simulations and evaluation. Mostly functions, loops, lists and dictionaries. |
| `data.py` | Current-season selection, source downloads, kickoff time zones, roster/injury filtering and forecasts. Parallel downloads are just a small convenience helper. |
| `schedule.py` | Which NFL week to show, game states and kickoff locks. |
| `odds.py` | Server-side provider requests, quota headers, event matching and quote parsing. |
| `player_model.py` | Player-specific recent averages, opponent adjustments and prop distributions. |
| `prop_ui.py` | Player cards, on-demand line loading, caching and session leans. |
| `app.py` | Streamlit dropdowns, sliders, buttons and presentation. |
| `styles.css` | Colors, spacing and the sports-dashboard appearance. |
| `start.command` | macOS setup and automatic browser launch. |

The main score calculation is intentionally simple:

```python
first_score = (first_team_points_scored + second_team_points_allowed) / 2
```

The first model assumes a 2-point home advantage in the margin: add 1 point to the home side and subtract 1 from the away side. A neutral venue gets no home adjustment. Recent form uses the last five completed games by default, with season-to-date as an alternative. Historical data are not used as all-time team ratings.

Win probabilities come from a normal model of score margins, with uncertainty estimated from earlier current-season prediction errors. They are conditional on a decisive result; the app does not separately model NFL overtime or ties. Score outputs are expected points, so decimals are intentional. The simulated chart illustrates the assumed margin distribution; more simulations do not make the underlying model more accurate.

Team-yardage and turnover projections average an offense's observed production with its opponent's allowed production. They have not yet received separate predictive validation. Missing detailed stats remain unavailable instead of becoming invented projections.

## How the initial player estimates work

The provider supplies the **line**, not our prediction. We match a player's name
to exactly one current-roster GSIS ID. Ambiguous/unmatched players retain their
real line but receive no model lean. We use the last five available appearances
for that player and stat, from completed games this season. Bye weeks are not
invented zero-stat appearances. Missing detailed data does not become zero.

The expected stat is the player's recent average times an opponent allowance
factor (opponent's last-five allowance divided by current-season league average,
limited to 0.75–1.25 as an explicit modeling assumption). Receiving-yard defense
uses opponent passing yards allowed. Selected outdoor weather scales passing
and receiving yards with the existing, unvalidated weather assumptions.

Yardage probabilities use the player's recent standard deviation, with a small
adjustment for estimating the mean from five appearances. Count stats use a
Poisson model, which assumes variance equals the mean. Counts cannot be
negative. Normal yardage outcomes are rounded to whole yards; integer-line push
probability is kept separate. A directional lean requires at least 55% of
non-push model outcomes on one side. This threshold is a display choice, not a
validated profitable edge. A Poisson model may understate variability; five
appearances are a small sample and recent zero-usage games can change a role.

Game-total mean is the current team score estimate summed across both teams.
Its uncertainty is the spread of **total-score errors** from earlier-week base
predictions, with at least 20 errors required. Margin uncertainty is not reused
for totals. Normal whole-point rounding also retains integer-line pushes.

Player and total probabilities have not been calibrated against an untouched
sample or historical sportsbook lines. The free feed does not provide the paid
historical line archive. For ordinary books, displayed model vs no-vig book
probability is an unvalidated comparison, not a measured betting advantage.
PrizePicks indicative prices are excluded from that comparison.

Marking a player unavailable blocks their projection. If the primary passer
from the team's last five games is unavailable, teammate projections also
receive no model lean. Replacement-QB effects, teammate target redistribution
and replacement quality are not implemented.
Team-model injury point adjustments are not reused as player-stat adjustments.
Do not assume a changed lineup has been fully modeled. Full-game estimates use
final stats including overtime. The app does not settle picks; participation,
void and push treatment must follow the selected book's actual rules.

Personal leans and pregame simulations are saved in the current browser session
only. Their stored scenario/quote does not change automatically, and kickoff
prevents updates. They are not durable accounts, bet slips or wager placements.

## How evaluation avoids looking ahead

The evaluation walks through the current regular season one week at a time. Each matchup requires at least three earlier games for both teams. A whole week's predictions are made before that week's results are added to history. Probability uncertainty uses earlier prediction errors only. Winner accuracy is compared with the home-team baseline on the same games. Actual ties are excluded from winner accuracy and Brier score; score error still includes them.

This is a development backtest, not an untouched prospective test or a guarantee of future accuracy. Using the Results tab to select a form window is model development. A later, frozen model should also be tested on games that have not yet been played.

## Scenario assumptions and limits

- Injury and weather adjustments are initial, editable assumptions, not learned causal effects. Base-model backtest results do **not** validate those adjustments.
- Lineup suggestions use observed offensive participation shares, plus small fixed assumptions for linemen and defenders. Defensive absences affect the opponent's expected scoring. These suggestions cannot measure replacement quality, matchup-specific roles, or the severity of a player's injury.
- Recent results may already reflect an absence. Leave the extra adjustment at zero to avoid counting it twice. An Out designation is a report, not a live confirmed-inactive list.
- The first model does not account for every factor, such as opponent-adjusted efficiency, rest/travel, coaching changes, or replacement quarterbacks. Those are directions for later measured improvements.
- Forecasts depend on published stadium coordinates, kickoff times and roof information. Retractable roof status may require a user override. Closed roofs ignore outdoor weather.
- If a required current-season feed is unavailable, the app reports that fact. It never silently substitutes a previous season or demonstration data.

## Sources

- [nflverse data releases](https://github.com/nflverse/nflverse-data): schedules, weekly team stats, rosters, injuries and player participation statistics.
- [nflverse team metadata](https://github.com/nflverse/nflverse-pbp/blob/master/teams_colors_logos.csv): names and team logo URLs.
- [nflverse update schedule](https://nflreadr.nflverse.com/articles/nflverse_data_schedule.html): when the underlying feeds update.
- [greerreNFL stadium metadata](https://github.com/greerreNFL/Stadiums): coordinates for kickoff forecasts.
- [Open-Meteo](https://open-meteo.com/): weather forecasts. Attribution is also shown in the app.

Team names and marks belong to their respective owners. This project is independent and is not affiliated with the NFL.

## Checks

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Checks cover season/date boundaries, week rollover, exact kickoff locks, TBA
times, home/away statistics, missing forecasts, prior-week-only evaluation,
player identity/availability, integer pushes, quote parsing/staleness, caching,
rate-limit backoff, and the scheduled/custom interface. Fixtures are real
source-derived subsets documented in `tests/fixtures/README.md`, not app fallback
data. Offline tests do not spend credits. Live odds coverage still requires your
own configured key and has not been verified by these tests.
