# CarOptimization

Educational vehicle specification, longitudinal dynamics, fuel economy, and multi-objective tuning dashboard.

**Application stack:** React, JavaScript, HTML, CSS, Vite and Chart.js; Python, Flask, Flask-CORS and JSON. Python unittest covers the engineering and API code. Node's built-in test runner and Playwright provide frontend/browser verification.

The application has no database. Vehicle specifications are JSON, calculations run in Python, and React owns form and presentation state.

## Public URL: https://caroptimization.onrender.com/

## Start the application on Windows

Run commands from the stated folders in two PowerShell terminals.

### Backend — terminal 1

From `D:\car-simulation`:

```powershell
.\.venv\Scripts\python.exe -m backend.app
```

API: http://127.0.0.1:5000/api/health

### Frontend — terminal 2

```powershell
Set-Location -LiteralPath "D:\car-simulation\frontend"
npm.cmd run dev
```

Dashboard: http://127.0.0.1:5173

Vite forwards `/api` requests to Flask. The development server uses a fixed port so a second instance fails clearly instead of silently moving to another port.

### Set up a fresh working copy

Use Node.js LTS (22.12+; development verified on Node 24) and Python 3.12+.

From the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Set-Location frontend
npm.cmd ci
```

Your current virtual environment and dependencies are already installed.

### Serve the built dashboard through Flask

```powershell
Set-Location -LiteralPath "D:\car-simulation\frontend"
npm.cmd run build
Set-Location ..
.\.venv\Scripts\python.exe -m backend.app
```

Visit http://127.0.0.1:5000. Flask serves `frontend/dist` and its APIs from the same origin. Vite preview alone does not provide the API proxy; use Vite development mode or Flask for an integrated application.

Flask's debug server is intended for local educational development. A public deployment requires production hosting configuration.

## Application workflow

1. Load the reference dataset or edit all vehicle fields.
2. Check the data-source tags: reference template, modelled value, assumption, or user input.
3. Validate inputs. Blank fields are not silently replaced by reference values; zero driver mass is preserved.
4. Simulate stock, or change the manual tuning controls and simulate that configuration.
5. Select a stage, objective, balanced weights, and both operational constraints.
6. Run the exhaustive tuning search.
7. Inspect stock/configuration scorecards, the engineering explanation, detailed comparison, top five, and six charts.
8. Read the mathematical appendix and dataset provenance notes.

Manual tuning controls apply to **Simulate tuning**. **Optimization** searches the selected stage grid independently of those manual controls.

Editing inputs marks displayed results as stale until a new calculation completes. Controls are disabled during requests. Results are held in browser memory and are not saved across reloads.

## Main files

```text
car-simulation/
├── backend/
│   ├── app.py                 Flask routes and built-frontend serving
│   ├── validation.py          Specification validation and normalization
│   ├── tuning.py              Tuning and objective input checks
│   ├── vehicle_model.py       Composition, stock data, cloning, tuning
│   ├── engine.py              Torque curves and tuning response
│   ├── transmission.py        Ratios, wheel force, RPM, shift thresholds
│   ├── physics.py             SI equations and numeric guards
│   ├── simulation.py          Acceleration integration and terminal speed
│   ├── fuel_model.py          Fuel-type-specific BSFC and cruise economy
│   ├── evaluation.py          Shared single-configuration evaluation
│   └── optimizer.py           Grid search, constraints, scores, Pareto
├── data/sample_vehicle.json   Reference specifications and provenance
├── frontend/
│   ├── src/App.jsx            Request lifecycle and dashboard state
│   ├── src/api.js             JSON request/error handling
│   ├── src/data.js            Form serialization and display helpers
│   ├── src/fields.js          Declarative form fields
│   ├── src/components/        Form, tuning, results, charts, appendix
│   ├── src/styles.css         Responsive engineering dashboard design
│   ├── tests/                 Node unit tests
│   ├── e2e/                   Real-browser integration checks
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.js
├── tests/                    Python model, simulation, optimizer, API tests
├── docs/                     Architecture, milestones, verification report
├── requirements.txt
└── .gitignore
```

## REST API

| Endpoint | Body | Result |
|---|---|---|
| GET /api/health | None | Server identity and status |
| GET /api/sample-vehicle | None | Validated reference specifications |
| GET /api/options | None | Stage grids, counts, tuning bounds, simulation settings |
| POST /api/validate | Complete specification object | Validity, errors, warnings, normalized data |
| POST /api/simulate | `vehicle_data` and optional `tuning` | Stock and configured metrics, telemetry, curves and fuel breakdown |
| POST /api/optimize | `vehicle_data`, stage, objective, weights and constraints | Recommendation, top five, frontier and evaluated summaries |

POST requests use `Content-Type: application/json`.

Validation failures return HTTP 400, non-JSON requests 415, missing routes 404, and oversized requests 413. HTTP errors return JSON. A valid optimization request with no feasible solution returns HTTP 200 and `status: "no_feasible_solution"`.

Simulation/optimization responses contain `stock` and `recommended` evaluation objects. Each evaluation includes `metrics`, `parameters`, `telemetry`, `engine_curves`, `fuel_breakdown`, `fuel_economy`, and `gearbox_summary`. A no-solution response has `recommended: null`.

### Live API example

With Flask running, use PowerShell:

```powershell
$reference = Invoke-RestMethod "http://127.0.0.1:5000/api/sample-vehicle"
$body = @{
    vehicle_data = $reference.data
    stage = 1
    objective = "balanced"
    perf_weight = 0.7
    eff_weight = 0.3
    max_fuel_loss_pct = 10
    max_perf_loss_pct = 15
} | ConvertTo-Json -Depth 12

$result = Invoke-RestMethod "http://127.0.0.1:5000/api/optimize" -Method Post -ContentType "application/json" -Body $body
$result.recommended.metrics
```

## Test and verify

Backend, from project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```

Frontend, from `frontend`:

```powershell
npm.cmd run check
npm.cmd run test:e2e
```

`check` runs nine Node tests and builds production assets. Browser checks start their own Flask/Vite servers on ports **5501/5175**, run the real UI workflow, and close their own processes. They also verify Flask serving the built dashboard. Build first.

The browser check uses an installed Edge/Chrome executable on Windows. Otherwise install Chromium:

```powershell
npx.cmd playwright install chromium
```

Optional environment variables for browser tests: `PYTHON_EXECUTABLE` and `BROWSER_EXECUTABLE`. For a non-default development API address, set `API_PROXY_TARGET` before starting Vite.

Browser screenshots are saved to `frontend/test-artifacts/`. See [the verification report](docs/VERIFICATION.md).

## Engineering interpretation

The bundled vehicle is a reference 2005 Maruti Suzuki Omni: 796 cc, three cylinders, 37 PS at 5000 RPM, 62 Nm at 3000 RPM, 800 kg curb mass plus 75 kg driver, four-speed RWD.

The source labels inherited from the reference project have not been independently verified. Aerodynamic values, drivetrain efficiency, driver mass, and rolling resistance include explicit estimates or assumptions.

Verified stock model outputs:

| Metric | Value |
|---|---:|
| 0–60 km/h | 10.18 s |
| 0–100 km/h | 36.06 s |
| Combined fuel economy | 18.62 km/L |
| Combined consumption | 5.37 L/100 km |
| Top-gear terminal-speed estimate | 111.7 km/h |
| Maximum speed in the short acceleration trace | 100.6 km/h |

The terminal-speed estimate is calculated separately from the short timed run. The old reference's displayed 100.6 km/h reflected that short trace.

The reconstructed torque curve can have a peak power slightly above the supplied rating between anchors. Scorecards explicitly report **modelled peak power**, while retaining output at the rated RPM separately.

## Limitations

- Straight-line level-road dynamics with fixed atmosphere and assumed tyre friction/axle fractions.
- Catalogue-anchor torque reconstruction and assumed tuning response coefficients.
- Fixed shift delays and simplified clutch launch; no detailed automatic gearbox or turbo dynamics.
- Economy uses 45/65/85 km/h steady modes, distance weights 35/40/25%, and a fixed 8% overhead.
- Cruise RPM must be within idle/redline and required power must be available; infeasible modes produce null economy.
- Top speed assumes top-gear force equilibrium, not a validated all-gear real-world maximum.
- Unreached acceleration milestones remain null. Optimization requires measurable stock 0–100 time within 65 s and a feasible reference fuel cycle.
- Grid optima are discrete search results, not guaranteed continuous/global optima or physical calibration advice.
- No cornering, suspension design, structural stress, emissions, thermal durability or vehicle-body/3D editor.
- Synchronous calculations, one bundled reference vehicle, no persistent storage.

Study [the architecture and algorithms](docs/ARCHITECTURE.md) and [the completed milestones](docs/MILESTONES.md). Commit creation and GitHub publishing are left to the project owner.
