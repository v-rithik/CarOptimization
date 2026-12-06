# Final verification

Verified locally on 2026-11-25 in D:\car-simulation.

## Results

| Check | Result |
|---|---|
| Python unittest full suite | **63 passed**, 0 failures/errors; approximately 23 seconds |
| Frontend Node unit tests | **9 passed**, 0 failures |
| Vite production build | Passed; 42 modules transformed |
| Real-browser integration | **3 workflow groups passed**, 0 failures; approximately 23 seconds |
| Python imports/syntax | 20 backend/test Python files parsed successfully; imports also exercised by unittest |
| Python dependency consistency | No broken requirements found |
| npm dependency installation audit | 0 vulnerabilities reported |

The browser checks run against actual Flask/Vite processes, not mocked simulation/optimization responses. Synthetic failures are used only to verify recoverable error handling.

### Python coverage

- Validation and normalized payloads, including zero driver mass, malformed sections, finite values, RPM order, gear ratios, wheel radius and optional curves.
- Physical equations, curve interpolation, gearing, shift cap, independent clones and atomic tuning.
- Reference acceleration times, determinism, telemetry alignment, physical sensitivity and time-step convergence.
- Petrol/diesel economy, idle handling, infeasible cruise, and consistent drivetrain efficiency.
- Both stage grids, all three objectives, normalized weights, hard constraint rejection and Pareto dominance.
- Actual simulation/optimization routes, malformed JSON, option validation, no-solution/undefined metrics, and unexpected JSON 500 errors.

### Browser coverage

- Reference loading and validation through real HTTP requests.
- Zero driver payload, dynamic four/six gear inputs, and wheel radius updates.
- Stock and manually tuned simulations.
- Stage 1 performance and Stage 2 balanced search, including weight changes.
- Mobile efficiency search.
- Five ranked rows and six canvases containing painted chart data.
- HTTP 400 feedback and recovery after a synthetic HTTP 500.
- Responsive layouts at 320, 375, 768, 1024 and 1440 pixel widths with no document-level horizontal overflow.
- Built React dashboard served by Flask with same-origin API requests.

Screenshots were inspected for desktop results, charts and mobile chart presentation:

- [Desktop results](../frontend/test-artifacts/desktop-results.png)
- [Desktop charts](../frontend/test-artifacts/desktop-charts.png)
- [Mobile results](../frontend/test-artifacts/mobile-results.png)
- [Mobile charts](../frontend/test-artifacts/mobile-charts.png)

Screenshots are generated local artifacts and excluded by .gitignore.

## Commands

From the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```

From frontend:

```powershell
npm.cmd run check
npm.cmd run test:e2e
```

The browser tests use temporary ports 5501 and 5175 and close their own servers/browser after completion. They do not stop unrelated services. Edge/Chrome is detected on Windows; otherwise run `npx.cmd playwright install chromium`.

## Issues found and fixed

- Canvas inline widths briefly exceeded the viewport during narrow-screen resize. A container maximum-width rule prevents overflow while Chart.js resizes.
- Unreachable cruise speeds now produce null economy; RPM must be within idle/redline and engine power must cover road load.
- Fuel calculations use the validated drivetrain efficiency without silently increasing low efficiencies to 0.5.
- Fuel type is selected consistently in single simulation and optimization.
- Terminal-speed prediction is separated from the short timed-run maximum.
- The reported shift threshold matches the redline cap.
- Missing/non-finite inputs and malformed option types receive controlled JSON errors.
- Unexpected service errors return JSON 500 responses, including during development, while diagnostics remain in the backend logs.
- Zero driver mass is preserved; baseline fuel charts receive actual baseline data.
- Input edits mark old results stale, actions lock during requests, and failures restore controls.

## Verified environment

- Python 3.12.14
- Flask 3.1.3; Flask-CORS 6.0.5
- Node 24.18.0; npm 11.16.0
- React / React DOM 19.3.1
- Chart.js 4.6.2
- Vite 7.3.8; React plugin 5.2.0
- Playwright 1.65.1 (development verification only)

Dependency versions resolved by npm are recorded in package-lock.json.

All seven implementation milestones are documented in MILESTONES.md. No commits, pushes, Git initialization, or Git history modifications were performed during implementation. The reference project was not modified.
