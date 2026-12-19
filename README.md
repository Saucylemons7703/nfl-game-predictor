# NFL Game Predictor

A Python website for exploring current-season NFL matchups. Pick an upcoming game or create any head-to-head matchup, review team form, adjust the venue, weather and lineups, and explore estimated scores and win probabilities.

This is an educational first model with measured historical results. Its accuracy is a work in progress. Scenario adjustments are assumptions that users can inspect and edit.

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
- Upcoming scheduled games and custom matchups; same-team matchups are prevented.
- Team logos, records, recent form, a scoreboard, win-chance bar, and projected team passing yards, rushing yards, and turnovers.
- A stadium selector, separate home-field setting, indoor/outdoor switch, and editable weather conditions.
- Kickoff-hour Open-Meteo forecasts when stadium coordinates and a forecast are available. Missing forecasts are explicitly labeled as manual scenarios; today's weather is never silently used for a later kickoff.
- Current roster selections and the injury report for the selected matchup's week. Older reports are not substituted. Listed Out players appear in the selections, but optional lineup scoring adjustments are off until the user applies them.
- 10,000 simulated margins, using a fixed random seed so comparisons are reproducible.
- A current-season **Model Results** tab comparing the base model with always picking the home team.
- Separate source-update and fetch timestamps, a refresh button, and explicit unavailable-feed messages. Feeds are checked every 15 minutes on the next interaction or when refreshed. These are snapshots, not live play-by-play updates.

## Read the code in this order

| File | Responsibility |
| --- | --- |
| `model.py` | Team summaries, score estimates, win probabilities, simulations and evaluation. Mostly functions, loops, lists and dictionaries. |
| `data.py` | Current-season selection, source downloads, kickoff time zones, roster/injury filtering and forecasts. Parallel downloads are just a small convenience helper. |
| `app.py` | Streamlit dropdowns, sliders, buttons and presentation. |
| `styles.css` | Colors, spacing and the sports-dashboard appearance. |

The main score calculation is intentionally simple:

```python
first_score = (first_team_points_scored + second_team_points_allowed) / 2
```

The first model assumes a 2-point home advantage in the margin: add 1 point to the home side and subtract 1 from the away side. A neutral venue gets no home adjustment. Recent form uses the last five completed games by default, with season-to-date as an alternative. Historical data are not used as all-time team ratings.

Win probabilities come from a normal model of score margins, with uncertainty estimated from earlier current-season prediction errors. They are conditional on a decisive result; the app does not separately model NFL overtime or ties. Score outputs are expected points, so decimals are intentional. The simulated chart illustrates the assumed margin distribution; more simulations do not make the underlying model more accurate.

Team-yardage and turnover projections average an offense's observed production with its opponent's allowed production. They have not yet received separate predictive validation. Missing detailed stats remain unavailable instead of becoming invented projections.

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

The checks cover season/date boundaries, future-score exclusion, matching-week injury reports, home/away statistics, defensive scenario effects, reproducible simulations, missing forecasts, look-ahead prevention, and the scheduled/custom interface flow. Interface tests use deterministic test data and do not need internet access.
