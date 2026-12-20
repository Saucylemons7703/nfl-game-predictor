# NFL Game Predictor project rulebook

These instructions apply to every prompt and change anywhere in this repository.
The user's current instructions take precedence. Read applicable nested instructions
before changing a subdirectory.

## Current setup gate and learning constraints

- The user requested this rulebook and a strict root .gitignore before further
  feature work. After creating these two files, stop and ask for the preferred
  technology stack and NFL/odds data sources. Do not implement features, migrate
  frameworks, subscribe to APIs, or deploy until these choices are resolved.
- Once the user resolves a choice, continue within that authorization; do not
  repeatedly request the same approval.
- Resolved: keep Python and Streamlit, retain current nflverse/Open-Meteo data,
  and start player-line integration with The Odds API's free plan. No paid
  subscription has been authorized. The user approved Streamlit Community Cloud
  hosting; prepare and deploy within the free service where account access is
  available. Sign-in and private secret entry must be completed by the user.
  Credentials are configured
  privately by the user. The user reports their local key loads real player
  cards; never read or request that key in chat or copy it into this workspace.
- Current approved UI direction: five visible focus-carousel cards, with a
  larger center and prominent immediate neighbors; contextual Player Lines
  below team analysis; no personal lean/pick controls. Default to season-to-date
  form and official venue/weather/reports. Keep optional scenario controls in
  Advanced settings. Player Lines are always visible below the team analysis,
  with larger portraits and subtle directional card tints. Carousel scrolling,
  swiping and arrows browse locally; only clicking a card/View matchup or Enter
  commits a selection. Keep that committed game ID outside picker widget state.
  Give the finder a widget key scoped to the committed game so an already-opened
  picker's stale browser value cannot replace a carousel selection on the next
  toggle or page rerun. Verify this with the finder opened before using the carousel.
  Never automatically load player lines: require Load player predictions for
  each selected game/category/book, including returning to a previous selection.
  Show the shared-credit warning before the button and a visible site/API balance
  with last-check time and monthly reset date. Free event/usage checks share a
  60-second cache; paid quotes retain the 15-minute cache. Never poll paid odds
  on clock reruns, selections, local browsing or advanced settings. Label
  last-five results with W/L/T meanings and oldest-to-newest ordering.
- Approved player workload assumptions: a top-two target earner out gives one
  receiving boost up to 10%; the leading RB out gives the next available RB up
  to 25% on rushing props. Scale by missing teammate usage in the player's same
  baseline games, cap workload boosts at 25%, and show the assumption on cards.
  Keep current-roster/position checks, five-appearance and QB-out safeguards.
  These are simple editable coefficients, not fitted injury effects or evidence
  of better accuracy. Keep further modeling changes small and discuss them first.
- Approved defensive injury assumptions: add up to 5% receiving yards for an
  unavailable regular opposing CB, or 5% rushing yards for a regular DT/NT.
  Infer regular defenders from >=50% defensive snaps in at least three games in
  the same opponent baseline. Scale by regular participation, apply once per
  stat, match PFR/GSIS IDs through current rosters, and skip missing coverage.
  No manual injury toggles are required. Clearly distinguish inferred roles
  and assumed coefficients from official starters or measured effects.
- Public odds calls must respect the owner's monthly credit ceiling (default
  400 provider-reported used credits) in addition to shared caches and provider
  quotas. Keep this owner setting server-only and allow free event discovery
  to observe quota resets. No guaranteed abuse-proof or multi-server budget
  enforcement claims; the API key is never shared with visitors.
- Approved results milestone: archive only default scheduled-game predictions
  in season JSON files on a separate `prediction-history` branch. Use the same
  scoring and default conditions as the app, with season-to-date form and no
  optional injury-point or scenario overrides. A scheduled GitHub workflow is
  the writer; the public Results view is read-only and uses no Odds API credits.
  Keep the latest successful pregame snapshot, its inputs, retrieval timestamps
  and model commit. Never reconstruct missing records from completed games or
  rewrite locked records when the model changes. Exclude missing/changed
  schedules from grading, and ties from winner accuracy. Record only in the
  final 24 hours with a two-minute cutoff buffer; schedules are best-effort.
  The user has now authorized publishing and activating this milestone.
  Further prediction types or modeling changes still need separate discussion.
- Approved recap milestone: completed Results rows link to a finished-game page
  using the existing matchup graphics, actual final points, net passing/rushing
  yards, total offense and turnovers. An Offense/Defense toggle shows up to three
  real players from each team, with portraits and role-relevant box-score stats.
  Match player identity/team to that game's stat rows, not today's roster. Recaps
  work without a saved prediction or a working archive; never invent missing stats.
  Keep highlight selection simple and explained. The user reviewed the local
  visual concept and authorized publishing this recap milestone.
- Current navigation correction: keep the weekly carousel in place and render a
  confirmed final's recap directly in the forecast area. Clicking an upcoming
  game restores its forecast. Finished games skip pregame settings, Player Lines
  and simulation controls entirely. Results uses an in-app row button to open
  a recap in the same tab, with Back preserving season/week. Do not open new
  tabs or redirect carousel selections. The user reviewed the complete local
  recap and has authorized publishing this correction and the card refinements.
- The full inline recap must include the final scoreboard, side-by-side actual
  team totals and the full headshot/player section, not just the score and team
  table. Keep three players per team behind the Offense/Defense toggle. Show QB
  completions/attempts alongside passing yards, TDs and interceptions; show
  role-specific offensive contributions. Defensive cards adapt to the actual
  statline: prioritize defensive TDs, safeties, takeaways, forced fumbles and sacks,
  then use position to order TFLs, QB hits, passes defended and tackles. Show up
  to four nonzero contributions, with remaining contributions below; do not pad
  cards with zero interceptions or invent unavailable stats. Keep the existing
  page scale, player portraits and subtle team-color gradients. Preview the
  entire panel so player cards are not cut off. This refinement is approved to push.
- The user has completed UCSC CSE 30. Prefer readable functions, loops, lists and
  dictionaries. Explain unfamiliar libraries and separate model logic from UI
  and data access. Explain advanced stack tradeoffs before introducing them.
- The existing application predates this rulebook. These are requirements, not a
  claim that existing code already meets every requirement. Identify relevant
  gaps before expanding a feature.

## Security

- Never hardcode sports API keys, database secrets, tokens or passwords.
  Use server environment variables or the deployment platform's secret store.
- Local credentials belong only in ignored secret files. Never ask the user to
  paste keys into chat, commit them, expose them in frontend bundles, or print
  them in logs, error messages, screenshots or URLs returned to users.
- Fetch all external NFL data on the backend/server side, including schedules,
  statistics, rosters, injuries, odds, props and related weather data. Keep
  authenticated provider calls and credentials off the client.
- Review the actual diff before committing. A .gitignore cannot protect a
  hardcoded value inside a tracked file or remove already-tracked credentials.
  If a real credential is found, avoid disclosing its value and address its
  removal and rotation with the user.

## Real data and honest modeling

- Never leave fake team statistics, hardcoded scores, fabricated betting lines,
  example results presented as live data, or TODO feature placeholders in code.
- Use real, verifiable data structures and stable provider event, player and
  market identifiers. Source-derived fixtures must record their provenance.
- Missing data must be explicitly unavailable. Never silently substitute a
  prior season, an old injury report, made-up odds or demonstration data.
- Show source, season/week, coverage, source update time and retrieval time.
  A retrieval timestamp is not proof that the underlying information is fresh.
- Numeric model assumptions must be named, explained and evaluated; they must
  not be presented as measured injury/weather effects without evidence.
- Evaluate predictions using only information available before their cutoff.
  Keep development backtests distinct from prospective or untouched tests.
- User confidence ratings are subjective preferences, separate from measured
  model confidence and probability calibration.

## NFL schedules, time zones and locks

- Account for bye weeks, Thursday/Saturday/Sunday/Monday games, overtime ties,
  playoff rules, neutral venues, postponed/cancelled/rescheduled games, and the
  season-year crossover in January/February.
- Define the weekly slate by the provider's season, season type and NFL week,
  rather than by the viewer's calendar week. Include the full slate with live,
  finished and locked states. Do not invent bye-week matchups.
- Automatically select the relevant NFL week and advance after that week's
  actual slate is complete; account for postponed games and provider updates.
  Support browsing adjacent weeks without silently changing the selected week.
- Normalize kickoff timestamps to timezone-aware UTC on the server. When an
  upstream source supplies Eastern time, convert it explicitly with daylight
  saving rules. Convert UTC to the viewer's actual IANA timezone for display;
  never hardcode one user's timezone for all viewers.
- Treat missing/TBA kickoff times as unknown. Do not invent a kickoff time to
  enable predictions or simulate a forecast timestamp.
- Lock scheduled-game predictions, prop picks and saved pregame scenarios at
  kickoff, enforced using server time on every relevant operation. A disabled
  button or a stale cached page is not sufficient enforcement.
- Keep recorded pregame predictions immutable after the lock. A custom,
  unscheduled what-if simulation must be clearly separate and cannot unlock or
  masquerade as a scheduled-game pregame prediction.
- Treat overtime and ties correctly in outcomes, totals and settlement.
  Explicitly distinguish NFL outcome probabilities from any market that treats
  a tie as a push or void. Never assign tie probability in elimination playoffs.

## Player and game props

- Import actual available markets for the selected event and sportsbook. Do not
  promise every possible market when a provider does not supply it.
- Preserve the bookmaker, market, player/event identifiers, line, over/under
  prices and market update timestamp. Explain missing or stale coverage.
- Use target-specific player/game projections and appropriate uncertainty.
  Do not derive every player prop from a team score or force an unjustified pick.
- Compare the real line with the condition-adjusted model distribution. Show
  Over, Under or No clear edge as appropriate, including the probability and a
  concise reason. Distinguish a directional lean from an odds-adjusted edge.
- Account for whole-number pushes, participation/void rules and overtime
  inclusion according to the selected book's actual market rules.
- Weather/lineup overrides must be labeled as scenarios. Keep absences already
  reflected in recent form from being silently counted twice. Validate changes
  before claiming that they improve accuracy.

## Rate limits and reliability

- Cache external API responses on the server with bounded, feed-appropriate
  expiration. Share eligible caches across sessions; do not refetch full
  schedules and all props on every widget change or page refresh.
- Respect provider quotas, retry guidance and rate-limit responses. Use bounded
  retries/backoff and prevent refresh buttons from bypassing provider limits.
- Serve stale data only with clear age/status labels and an explicit policy.
  Prediction locks must remain correct even when feeds or caches are stale.
- Fetch only needed events, markets and books. Verify coverage and costs before
  enabling large all-props or full-week requests.

## Product design and distribution

- End users should use the hosted interface without installing Python, Git or
  VS Code. Keep developer startup commands out of the product flow.
- Preserve the sports-broadcast direction: deep slate/charcoal, subtle gradients
  using the selected teams' real primary colors, crisp facing logos, away @ home,
  records, a team-colored split probability bar and aligned numeric typography.
- Use green for favorable edges, amber for close calls and gray for locked or
  finished games. Keep typography, spacing, motion and copy deliberate and
  restrained. Avoid generic AI branding, hype and chatbot-style product copy.
- Show primetime, divisional and weather-alert badges only when supported by the
  underlying data. Pulse a live indicator only for a verified in-progress game.
- Keep subjective pick-confidence controls separate from model outputs.
- Ensure readable contrast, keyboard access, meaningful labels, responsive
  layouts and reduced-motion support. Attribute data and assets appropriately.

## Git hygiene and validation

- Keep changes modular. Preserve user edits and avoid unrelated rewrites,
  destructive cleanup, force pushes or commits containing credentials, local
  databases, generated builds or dependency folders.
- Run checks appropriate to the changed behavior. Verify kickoff boundaries,
  week/season transitions, time zones, ties, missing feeds and rate-limit
  behavior when those areas change. Never claim an unrun check passed.
- After each step, explain which files changed, what behavior changed, how it was
  checked, and any material limitations in concise, plain language.
