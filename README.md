# NFL Game Predictor

[**Try the live app →**](https://nfl--predictor.streamlit.app/)

Open the website in your browser; no installation is required.

A Python/Streamlit website for exploring current-season NFL games. Choose a
matchup, see its estimated score and win probabilities, then browse its player
lines directly below the team analysis. Defaults use season-to-date team form,
the scheduled venue, the kickoff forecast when available, and the matching
week's injury reports.

This is a learning project with a readable baseline model. Player probabilities
and scenario effects remain experimental; functional tests are not proof of
prediction accuracy.

## Open or update on your Mac

For your existing project folder:

```bash
cd ~/nfl-predictor-app
git pull --ff-only
bash start.command
```

The launcher installs changed requirements and opens the website automatically.
Keep that Terminal window open; Control+C stops the server. Subsequent launches
can also use `start.command` directly. If your clone is in a different location,
open that project folder instead. The full folder contains `app.py`, this README,
and `.streamlit`; a single plain file named after the project is not a clone.

For a first download:

```bash
git clone https://github.com/Saucylemons7703/nfl-game-predictor.git ~/nfl-predictor-app
cd ~/nfl-predictor-app
bash start.command
```

Python 3.12 or newer is recommended. The interface uses Streamlit 1.68 or newer
for tracked, lazy expanders and the small carousel component. There is no Node
build step and no separate frontend framework to install.

In Codespaces, run `python -m streamlit run app.py --server.address 0.0.0.0`
and choose Open in Browser for port 8501. All game inputs are in the website.
GitHub hosts the code; Streamlit Community Cloud can host the interactive app.
GitHub Pages cannot run this backend or protect an API key.

## Publish on Streamlit Community Cloud

Open [Community Cloud](https://share.streamlit.io/) and sign in with your GitHub
account. Choose **Create app → Yup, I have an app**, then use:

| Setting | Value |
| --- | --- |
| Repository | `Saucylemons7703/nfl-game-predictor` |
| Branch | `main` |
| Main file | `app.py` |
| Python version, in Advanced settings | `3.12` |

The repository already includes its dependencies and Streamlit configuration.
In **Advanced settings → Secrets**, privately copy the contents of your ignored
local `.streamlit/secrets.toml`. Never paste the key into chat or GitHub. You can
also set `ODDS_MONTHLY_CREDIT_LIMIT = "400"` in that private settings panel;
400 is the default. Save and deploy. Without a privately configured odds key,
team predictions work and Player Lines explains that its feed is unavailable.

The deployed app is live at [nfl--predictor.streamlit.app](https://nfl--predictor.streamlit.app/).
Visitors use the site without receiving permission to edit the repository.
Their scenarios are kept in their own sessions. Editing a downloaded copy or a
fork changes their copy.

Cloud setup reference: [official deployment instructions](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy).

## Connect player lines privately

Get a free key from [The Odds API](https://the-odds-api.com/). In VS Code, create
`.streamlit/secrets.toml` inside this project, keep the quotes, and replace the
instruction below with your key:

```toml
ODDS_API_KEY = "paste-your-free-key-here"
```

Save and restart the app. Alternatively configure `ODDS_API_KEY` as a server
environment variable. The secret file is ignored by Git. Never put the key in
chat, a Python file, the README, or a GitHub issue. Updating the repository does
not replace an ignored local secret file. A future host should use its own
server-side secret settings.

## How the interface works

- **Focus carousel:** five unique matchup cards are visible on desktop when a
  slate has at least five games. The center scales to 1.16, immediate neighbors
  to 1.02, and outer neighbors to 0.85 at lower opacity. Horizontal trackpad
  scrolling, touch swipes, arrows and left/right keyboard keys browse locally,
  without rerunning Python or loading odds. Click a card, choose View matchup,
  or press Enter on the focused carousel to load that game's forecast and lines.
  The Viewing this game label distinguishes the loaded forecast from a preview.
  Navigation wraps through the same week's actual games. On mobile, adjacent
  cards peek around the focused game. Reduced-motion preferences are respected.
- **Full NFL week:** Thursday through Monday remain together. Finished games
  remain accessible; byes do not become invented games. Automatic week selection
  advances after the actual slate's results are complete. Browsing a particular
  week remains stable. The matchup dropdown is also searchable.
- **Forecast first:** the head-to-head board shows expected points, projected
  margin and total, team records/form, and a team-colored probability bar. Records
  are labeled W–L–T; recent results show the last five games, with a Win/Loss/Tie
  legend and oldest-to-newest ordering.
  Browser IANA timezone detection sets kickoff display; Preferences allows an
  override, with an explicit UTC fallback when detection is unavailable.
- **Advanced settings:** defaults use season-to-date form and official game
  conditions. Optional overrides cover home-field, roof, weather and unavailable
  players. Reset restores current actual defaults. There is no stadium picker;
  home-field overrides do not change an official game's venue. A custom matchup
  uses the selected home team's venue metadata and supports swapping teams.
- **Player Lines:** an always-visible section below team stats/reasons, shown for
  scheduled games. Category pills and a source selector choose what to load.
  A credit warning and **Load player predictions** button gate all paid requests;
  game/category/source changes require another click, even on returning to an
  earlier choice. The shared site/API credit counters, last usage-check time and
  monthly reset date stay visible before loading. Each loaded card has a
  source-backed portrait or initials fallback, its book
  line, model estimate, and one large **OVER**, **UNDER**, or **NO LEAN** result.
  Larger portraits, softly tinted backgrounds and accent borders distinguish
  Over in green, Under in orange, and No Lean in gray. Color denotes direction, not
  proven profitability. Six cards load first; Show more keeps all available
  players accessible. Ordering uses season involvement, not invented popularity.
  There are no personal lean buttons, saved prop picks or wager placement.
- **Possible margins:** an optional chart groups 10,000 illustrative simulations
  into named team-winning-margin ranges. The center is Within 3 points, not a
  claim about NFL tie probability. More draws reduce sampling noise, not model
  error. Pregame simulation snapshots are session-only and immutable at kickoff.
- **Results:** a separate view compares archived default predictions with
  published final scores. Choose a season/week to see predicted and actual
  scores, the winner pick, winner accuracy, average score error per team and
  total-points error. Saved times, kickoff times and the model commit are
  available below the table, along with the original JSON download.
  Completed games have a **View game →** button opening a recap in the current
  tab with the actual
  final score, team statistics and an **Offense / Defense** toggle. Each side
  shows up to three players per team, their real portraits when available and
  role-specific statlines. Back to results retains the original season/week.
  Recaps are available even without an archived prediction or during an archive
  outage. An upcoming, live, cancelled or unconfirmed game cannot open a final recap.

The weekly carousel stays in place when a finished game is selected. Its recap
replaces the forecast area directly below, with no page navigation or new tab.
Selecting an upcoming game restores the forecast in that area. Finished games
omit Advanced settings, Player Lines, credit counters and simulation controls.
The Results table uses a native in-app button, not an external link. Back to
results restores the selected season/week. Explicitly shared recap URLs remain
supported, without being used for carousel navigation.

Recap team totals use net passing yards (passing yards minus sack losses) plus
rushing yards. Turnovers are interceptions thrown plus fumbles lost; zero is a
reported zero, while missing data stays unavailable. Full-game stats include
overtime and can change after source corrections. Detailed team/player stats
can arrive after a final score, in which case the page says they are updating.

Player highlights use simple display rules: the leading passer plus two other
players with the most combined rushing/receiving yards on offense; takeaways,
then sacks, then combined tackles on defense. A player appears once per team.
These rules select highlights, not measured player grades. Player identities,
positions and team affiliations come from that game's weekly stats rather than
today's roster. Fewer than three valid players produces a coverage message.
Quarterback cards show completions/attempts, passing yards, TDs and interceptions.
Defensive cards adapt to actual contributions: defensive touchdowns, safeties,
interceptions, forced fumbles, opponent fumble recoveries and sacks come first.
Position then guides the remaining order: linemen emphasize tackles for loss
and QB hits, defensive backs passes defended, and linebackers tackles. Up to four
nonzero stats are prominent; further contributions appear underneath. Sparse
coverage produces fewer tiles, and a completely unavailable statline shows a
dash. These display rules do not change which three players are selected.
Running backs and receivers retain their role-specific stats. Player cards use
large headshots and subtle gradients from the game's team colors, at the existing
page scale. The [nflverse player-stat dictionary](https://nflreadr.nflverse.com/articles/dictionary_player_stats.html)
defines the additional defensive fields; defensive TDs use `def_tds` directly.
Only the visible side's six portraits are requested. Recaps use cached public
box-score/metadata feeds, with no betting-odds calls or new paid data service.

Missing weather, roof information, reports or statistics are explicitly labeled.
Manual weather defaults are scenario inputs, not a fabricated forecast. Current
week injury reports populate availability automatically; no older report is
substituted. A report is not a confirmed inactive list. Loading a report does not
mean the model has measured every injury's impact.

## Permanent default prediction history

The recorder saves ordinary JSON dictionaries on a separate
`prediction-history` Git branch, one file per NFL season:
`predictions/<season>.json`. Git retains earlier versions, so app restarts and
Streamlit redeployments do not erase the history. The public app only reads
that branch. Visitors cannot write predictions to it, and the app needs no
GitHub write token or database credentials.

The workflow in `.github/workflows/record-predictions.yml` checks hourly, at
minute 17 UTC. Only scheduled games with confirmed kickoff times in the next
24 hours are eligible. It saves the latest successful forecast while there are
more than two minutes left before kickoff, then leaves that snapshot fixed.
Saving never depends on someone opening the website. A failed or delayed run
leaves the previous valid record intact; this is not an exact kickoff scheduler.

The stored record contains the unrounded score estimates, win probability,
projected team stats, team profiles, venue/weather inputs, reported unavailable
IDs, source retrieval times and model commit ID. It uses season-to-date form
and official defaults. Extra injury point assumptions remain off, matching the
default team model. Manual settings and session-only simulations never enter
the archive. The live forecast can change after an earlier snapshot was saved.
Neither recording nor Results requests player props or spends Odds API credits.

Results reads actual finals from the schedule feed and compares them with the
stored values; it never reruns today's model to manufacture an earlier pick.
Games without a genuine pregame record say **Not recorded** and do not affect
accuracy. Regular-season ties count toward score errors, but not winner
accuracy. Live/awaiting-result games are not graded. A changed kickoff or
matchup is excluded rather than silently changing a locked prediction. Missing
or unverifiable feeds show an unavailable message instead of fabricated results.
The archive and final-score reads share 15-minute server caches.

After the code is pushed to `main`, open GitHub's
**Actions → Record default predictions → Run workflow** to start it immediately,
or wait for the hourly schedule. The workflow creates the data-only branch on
its first successful save and writes only that branch. Its job requests
`contents: write` through the standard GitHub Actions token; no personal access
token or sports API secret is needed. Check the Actions run if recording fails
or repository rules block the history-branch write. Local workflow checks cover
first and later history-branch writes against a temporary Git remote; check the
actual Actions run to confirm production recording.

GitHub documents that scheduled runs may be delayed or dropped, and public
repository schedules can be disabled after 60 days without repository activity.
Check Actions for failures or a disabled schedule. See the
[official schedule limitations](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).
History begins when recording is enabled; older games will not be backfilled.
Deleting the repository/history branch would remove the hosted archive, so keep
a clone or use the Results JSON download if you want an additional backup.

## Loading speed and credits

Only clicking **Load player predictions** can request paid odds. Initial visits,
changing games/categories/sources, carousel browsing and one-minute clock checks
never load paid lines. Category/source preferences persist when changing games
or modes; a changed selection needs another explicit click. Once loaded, weather
and lineup changes can recalculate the model using the already-loaded quote.
The committed game ID is stored separately from picker widgets so their reruns
cannot reset the selected matchup. Identical requests share a 15-minute
server cache. The load button respects that cache; it does not force unlimited calls.
Provider rate-limit retry periods pause requests. Data & model notes shows the
provider's used/remaining credit headers, prices, timestamps and push probabilities.
Stale quotes receive no current model lean.

A free event-list request also checks provider credit usage, shared across
visitors for 60 seconds. The counter shows the last verified API balance and
the smaller balance available under the site's owner ceiling. Counts include
all visitors and any other usage covered by the provider's account headers.
Missing or invalid counts, or a snapshot from a previous UTC month, show an
unavailable balance rather than inventing a number. A failed free check can
retain the last verified balance, labeled with its original check time.
Invalid/missing usage headers do not refresh the verification timestamp. A just-completed paid request
updates the visible balance in the same render.

The provider documents resets on the first of each month but supplies no exact
reset timestamp in its usage headers. Display the calendar reset date and
approximate days, not a precise hourly countdown. On the first itself, say reset
day is today. [Provider reset FAQ](https://the-odds-api.com/manage/faqs.html) and
[free event/usage documentation](https://the-odds-api.com/liveapi/guides/v4/#get-events).

Public hosting also checks an owner-configurable monthly ceiling, default **400**
provider-reported credits used. This is an account-usage ceiling, not 400 credits
per visitor. Paid requests stop at the ceiling or if usage cannot be verified;
free event discovery can observe quota resets. Cached quotes and team predictions
do not spend additional odds credits. `ODDS_MONTHLY_CREDIT_LIMIT` is a server
environment/root secret setting, never a viewer control. The request lock shares
the gate across sessions on one server. This is not an atomic multi-server budget
service: other uses of the key or concurrent separate hosts can consume credits.
Hosting and caching do not make an app immune to abuse.

All NFL, weather and image downloads happen on the server. Team logos for the
weekly slate are cached together so browsing needs no further downloads.
Oversized full-resolution NFL portraits
are replaced with CDN-resized portraits using the same source image IDs, with an
ESPN-ID fallback. Visible photos download in parallel, alongside the weekly stat
feed. Images cache for 24 hours; failed image requests retry after 90 seconds.
Only the stat columns needed for projections are parsed and cached.

Ignored `.cache/feeds` and `.cache/images` files let a local restart reuse still-
fresh public data and images. Feed snapshots expire after 15 minutes; old feeds
are never silently served after expiry. Disk caches have bounded entry counts
and atomic writes. Read-only environments fall back to normal server downloads.
Authenticated odds data and keys are never written to these disk caches.
A first cold visit still needs network downloads; no subsecond cold-load claim
is implied. Separate server replicas have separate caches.

Pricing checked 19 December 2026: free 500 credits/month; the next plan is
$30/month for 20,000. One returned market for one bookmaker normally costs one
credit, regardless of player count; event discovery is free. Six markets across
16 games once per week costs 384–480 credits across four to five NFL weeks;
twice costs 768–960. Adding game totals as a seventh market costs 448–560 for
one pass. Different books, expired caches and other uses of the same key add
usage. Free access suits development; regularly refreshed public use may need
more allowance. No paid plan has been configured by this project.

See [provider usage costs](https://the-odds-api.com/liveapi/guides/v4/#get-event-odds)
and [book coverage](https://the-odds-api.com/sports-odds-data/bookmaker-apis.html).
PrizePicks is listed, but actual NFL/category coverage depends on the account.

## Read the code in this order

| File | Responsibility |
| --- | --- |
| `model.py` | Team averages, scoring, win chances, simulations and earlier-week evaluation. |
| `player_model.py` | Player averages, opponent adjustments, yard/count distributions and lean thresholds. |
| `defense_roles.py` | Infer regular defensive roles from snap shares and apply bounded injury assumptions. |
| `schedule.py` | Season/week grouping, game states and kickoff locks. |
| `forecast.py` | Shared venue/weather defaults and scoring used by the app and recorder. |
| `settings.py` | Current injury reports and optional scenario controls. |
| `prediction_archive.py` | Validate/save pregame JSON records and compare them with final scores. |
| `record_predictions.py` | Small command-line entry point used by the scheduled workflow. |
| `results_ui.py` | Read-only archive, final scores, comparison table and accuracy metrics. |
| `game_recap.py` | Actual team totals, game-specific player identities and simple highlight selection. |
| `recap_ui.py` | Final-score graphic, actual stat comparisons and offense/defense player cards. |
| `data.py` | Public source downloads, fresh disk snapshots, time zones and forecasts. |
| `odds.py` | Server-only authentication, event matching, quota handling and real quote parsing. |
| `assets.py` | Small source-backed portraits, fallback image sources and bounded image caching. |
| `prop_ui.py` | Contextual line loading, quota-safe interactions and readable player cards. |
| `app.py` | Main page flow, scoreboard, team statistics and outcomes display. |
| `carousel.py` | Pass verified fixture data and selection events between Python and the visual component. |
| `carousel.js` / `carousel.css` | Focus movement, swiping, keyboard access and depth styling only. No sports API calls or prediction math. |
| `styles.css` | Main page colors, type, spacing and responsive cards. |
| `start.command` | macOS launch/setup and automatic browser opening. |

## Model assumptions and limits

Team expected scoring averages a team's points scored with its opponent's points
allowed. Home-field contributes an assumed two points in the margin; a neutral
site gets zero. Season-to-date is the default; last five is an advanced option.
Win chances use a normal margin model with uncertainty from earlier prediction
errors. These probabilities are conditional on a decisive result. NFL ties are
counted in records, excluded from winner metrics, and not separately forecast.
Playoff winner probabilities do not add a tie outcome.

Evaluation walks through the current regular season a whole week at a time.
Both teams need at least three earlier games. The entire week is predicted
before its results enter training history. Development backtest reports winner accuracy,
the always-home baseline, score error and Brier score. These development results
are not an untouched future test. Changing the default window is not evidence
that future prediction accuracy improved.

Team passing/rushing/turnover estimates use offense and opposing allowances.
Weather coefficients and optional lineup point effects are explicit initial
assumptions, not measured causal effects. Absences may already affect recent
form; the extra injury point toggle starts off to avoid silently double-counting.
Defensive absences affect the opponent's scoring. Replacement quarterbacks and
replacement quality are not quantified. The player workload rules below change
individual props; they do not add another injury adjustment to team scores.

Player identity must match exactly one current-roster GSIS ID for either team.
Unmatched players keep their real line but receive No Lean. The last five
available appearances in completed current-season games provide each stat's
baseline; byes are not zero-stat games. Opponent allowance divided by league
average scales that baseline, capped at 0.75–1.25 as an explicit assumption.
Receiving-yard defense uses passing yards allowed. Weather affects passing and
receiving yards. An unavailable player gets no lean. If the recent primary passer
is unavailable, related player projections also receive no lean.

Two simple workload assumptions use the same five games as the player's baseline:

- One of the team's top two target earners being unavailable adds up to **10%**
  to remaining receivers' receiving yards and receptions. Apply this rule once,
  even when both target earners are unavailable.
- The leading RB by carries being unavailable adds up to **25%** to the next
  available RB's rushing yards and carries. Current roster positions exclude
  quarterbacks from this RB order. A tied carry order receives no extra boost.

Scale each boost by the fraction of baseline games in which the missing teammate
had targets/carries. For example, involvement in four of five games gives 80% of
the boost. No involvement means no extra boost; the baseline already covers
those games without that teammate's usage. This is a usage proxy, not a historical
injury diagnosis: missing rows do not prove that a player was injured. Roles are
inferred from verified current-roster players' usage, not an official depth chart.

`RECEIVING_WORKLOAD_BOOST`, `RUSHING_WORKLOAD_BOOST` and `MAX_WORKLOAD_BOOST`
are editable constants in `player_model.py`. The overall workload boost is capped
at **25%**. Yardage uncertainty scales with the adjusted mean; count probabilities
are recalculated from the adjusted mean. Five usable player appearances are
still required. Passing yards/TDs and game totals do not get these boosts.
Affected cards show the assumed percentage, teammate and baseline involvement.
The existing reported/overridden unavailable list drives the rules, with no extra
data requests or odds credits. These coefficients have not been fitted or shown
to improve accuracy; their effects need separate evaluation.

Defensive injuries add two further explicit assumptions: an unavailable regular
CB adds up to **5% receiving yards**, while an unavailable regular DT/NT adds up
to **5% rushing yards**. A regular defender is inferred from at least 50% of
defensive snaps in at least three of the opponent's same last-five baseline
games. GSIS IDs link current roster/injury identities to PFR snap-count IDs;
names are never used as a fuzzy join. The current matching-week Out list fills
availability automatically; users do not need to toggle injury assumptions.
Optional lineup overrides still represent what-if scenarios.

Each rule applies once, even with several absent defenders, and scales by the
fraction of those opponent baseline games with regular participation. Four of
five gives +4%; an absence already reflected throughout the window gives no
extra boost. Missing IDs or incomplete team/game snap coverage skip the extra
boost and are explained in Data & model notes. This is inferred participation,
not a verified game-day starting lineup or individual coverage assignment.
It does not alter receptions, carries, passing TDs, or the team score model.
Yardage uncertainty scales along with the mean. Constants and thresholds live
in `defense_roles.py`; they are assumptions, not fitted causal effects.
The current-season [nflverse/PFR snap feed](https://nflreadr.nflverse.com/reference/load_snap_counts.html)
is fetched on the server when needed and shares the existing 15-minute cache.
It consumes no Odds API credits.

Yardage uses recent standard deviation with mean-estimation uncertainty; counts
use a Poisson assumption. Poisson variance equals its mean and can understate
real variability. Integer-line pushes are separate. A directional lean needs
55% of non-push modeled outcomes on one side. The threshold is a display rule,
not a validated profitable edge. Game-total uncertainty uses total-score errors
from earlier-week base predictions, with at least 20 needed; margin uncertainty
is not reused for totals. Player and total probabilities need separate calibration.

Full-game projections use final stats including overtime. Participation, void,
settlement and push rules belong to the selected bookmaker; this app does not
settle wagers. PrizePicks indicative prices are not treated as measured value.

Scheduled analysis is locked with fresh server time, including checks after
slow data calls. TBA kickoff stays unknown and unavailable. Live status is shown
only if supplied explicitly; a passed kickoff without final scores is Locked /
awaiting result. Unknown cancellations or reschedules cannot be inferred from a
feed that lacks those flags. Custom what-if matchups cannot unlock recorded
scheduled predictions.

## Sources and checks

NFL data: [nflverse releases](https://github.com/nflverse/nflverse-data),
[team metadata](https://github.com/nflverse/nflverse-pbp/blob/master/teams_colors_logos.csv),
[stadium coordinates](https://github.com/greerreNFL/Stadiums),
[Open-Meteo forecasts](https://open-meteo.com/), and
[The Odds API](https://the-odds-api.com/).
Team names, marks and player images belong to their respective owners. This
project is independent and is not affiliated with the NFL or a sportsbook.

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Tests use documented, real source subsets in `tests/fixtures`, never app fallback
stats or fabricated live lines. They cover time/week boundaries, locks, missing
feeds, scenario defaults/reset, model math, selected-game persistence, caching
and rate limits. Archive checks cover pregame-only writes, cutoff boundaries,
round-trip records, reschedules, ties, missing history, read-only Results and
workflow execution against a disposable local Git remote. They use controlled
test clocks and source-derived fixtures; these test records are not historical
predictions and are never shipped in the app. Browser checks cover local carousel
browsing, explicit selection, player-line category changes, keyboard access and
responsive layout, plus Results navigation and missing-history/outage states.
Testing the authenticated live odds feed still needs a privately configured key;
no user key is required for the offline checks.
