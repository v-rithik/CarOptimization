# Architecture and algorithm study guide

## Responsibilities

```mermaid
flowchart TD
    A[React forms and tuning controls] -->|JSON via /api| B[Flask routes]
    B --> C[Specification and tuning validation]
    C --> D[Vehicle with Engine and Transmission]
    D --> E[Acceleration simulation]
    D --> F[Fuel-consumption model]
    E --> G[Shared evaluation response]
    F --> G
    G --> H[Grid search and constraints]
    H --> I[Objective scores and Pareto frontier]
    G --> J[React results]
    I --> J
    J --> K[Chart.js and comparison tables]
```

The browser performs input collection, a wheel-radius preview, formatting and chart presentation. Python is authoritative for vehicle validation, wheel radius, performance, fuel economy, tuning effects, objective scoring and recommendations.

### Backend files

| Module | Key responsibility |
|---|---|
| app.py | Application factory, JSON HTTP handling, six API endpoints, built frontend serving |
| validation.py | Complete nested specification validation, finite values, RPM ordering, gear counts, tyre dimensions, optional torque points |
| tuning.py | Parameter bounds, whole-number shift deltas, effective shift limit, normalized objective weights |
| vehicle_model.py | Compose Engine/Transmission, preserve stock specifications/provenance, deep clone, atomic tuning |
| physics.py | SI constants, force equations, equivalent mass, traction and unit conversion |
| engine.py | Catalogue-anchor torque curve or measured points, interpolation, torque multiplier, power |
| transmission.py | Gear reduction, wheel torque/force, speed/RPM relationships, applied shift threshold |
| simulation.py | Standing-start integration, milestone interpolation, telemetry, separate terminal-speed estimate |
| fuel_model.py | Fuel-specific BSFC, road-load demand, feasible cruise modes, combined economy |
| evaluation.py | One consistent response builder reused by simulation and optimization |
| optimizer.py | Complete parameter products, hard rejection, scores, top five, Pareto frontier, explanations |

### Frontend files

- `App.jsx`: vehicle form, reference snapshot, tuning, settings, results, stale flag and request state.
- `api.js`: fetch, JSON parsing, HTTP errors, network failure messages, cancellation signals.
- `data.js`: convert form strings to numbers without replacing zero/empty values, derive radius preview, resize gear inputs, preserve data provenance.
- `fields.js`: declarative labels, types, choices, units and input bounds.
- `VehicleForm.jsx`: specification fieldsets, dynamic ratios, radius preview, optional measured torque JSON, reference notes.
- `TuningPanel.jsx`: stage/objective cards, weights, operating constraints, manual settings, action buttons.
- `Results.jsx`: scorecards, improvement direction, parameter comparison, top-five table, rationale.
- `Charts.jsx`: six Chart.js canvases with explicit creation/destruction lifecycle.
- `Appendix.jsx`: governing equations and scientific assumptions.
- `Shared.jsx`: panels, source tags and notices.
- `styles.css`: dark slate design, responsive grids, contained table scrolling, focus states and reduced motion.

React state is the source of truth for inputs. Numeric controls retain strings while editing so an empty field remains empty. Payload serialization rejects missing/non-finite entries and preserves legitimate zero values. Edited fields receive user-provided provenance.

## Data contracts

A specification contains `vehicle`, `engine`, `transmission`, `wheels`, `aerodynamics`, `resistance`, and optional `provenance_and_scientific_notes`.

Optional `engine.torque_curve_points` is a list of at least three [RPM, Nm] points. RPMs are finite whole numbers, distinct, and within idle/redline. Points are sorted before use.

Validation returns `valid`, `errors`, `warnings`, and `data`. Normalized data is returned only when valid.

An evaluation includes:

- `metrics`: acceleration times or null, reached flags, predicted terminal speed, trace maximum speed, acceleration, combined economy or null, modelled peak torque/power, output at rated RPM and termination details.
- `parameters`: requested tuning, effective final drive and actual capped shift threshold.
- `telemetry`: equal-length arrays for time, speed, engine RPM, gear, acceleration, distance, torque, power, drive force and drag.
- `engine_curves`: RPM, torque, kW and PS arrays with curve type and modelled peaks.
- `fuel_breakdown`: urban/suburban/highway operating-point results and feasibility.
- `gearbox_summary`: gear ratios and kinematic speed limits.

A stock specification export and a tuning package are separate. `Vehicle.to_dict()` exports baseline settings; `get_tuning_parameters()` exports the active tuning.

## Physics and engine calculations

Internal units are kg, m, s, N, m/s, Nm, kW and RPM. Display conversions use:

- km/h = m/s × 3.6.
- PS = kW × 1.35962.
- Power kW = torque Nm × RPM / 9550.
- Radius m = rim inches × 0.0254 / 2 + tyre width mm × aspect / 100 / 1000.

Forces:

- Drag = 0.5 × 1.225 × Cd × area × speed².
- Rolling = Crr × sqrt(clamp(nominal pressure / actual pressure, 0.5, 2)) × mass × gravity.
- Wheel torque = engine torque × gear ratio × final drive × drivetrain efficiency.
- Wheel force = wheel torque / radius, limited by assumed tyre-road traction.
- Equivalent mass = mass × [1 + clamp(0.04 + 0.0018 total_ratio², 0.04, 0.35)].
- Acceleration = (drive − drag − rolling) / equivalent mass.

The generated torque curve uses 68% of peak torque at idle, supplied peak torque at its RPM, power-derived torque at rated power RPM, and 78% of rated-power torque at redline. It preserves the reference quadratic/smoothstep blends, two-decimal torque samples and exact anchor inclusion. Binary search locates interpolation intervals.

Timing torque effect:
- Negative adjustment: 0.012 × degrees.
- 0 to +3 degrees: 0.008 × degrees.
- Above +3: 0.024 + 0.003 × delta − 0.001 × delta².

Mixture torque effect:
- Negative trim: 0.006 × trim percentage.
- 0 to +5%: 0.0035 × trim.
- Above +5%: 0.0175 + 0.001 × delta − 0.0008 × delta².

The total multiplier is clamp(1 + both effects, 0.85, 1.25). These coefficients are assumptions, not measured tuning maps.

## Acceleration integration

1. Begin stationary in first gear.
2. Hold launch engine RPM using the reference clutch-slip approximation until wheel-driven RPM catches up.
3. Trigger an upshift at min(base shift + adjustment, redline − 50).
4. During the fixed 0.25 s shift interval, drive force is zero.
5. Calculate drive, resistance, effective mass and acceleration.
6. Update speed with a 0.05 s step; distance uses updated speed as in the reference.
7. Interpolate actual speed crossings within the step for 60/100 km/h times.
8. Record telemetry every two steps (0.10 s).
9. Stop about one second after reaching 100, at equilibrium, stall, or the 65 s window.

A target not reached during the run has a null time. No multiplier-derived or sentinel acceleration time is presented.

Terminal speed is calculated independently from top-gear available force minus road resistance, bounded by redline. Engine-anchor/sample speeds locate the final positive-force interval; bisection refines the equilibrium. This is a top-gear model estimate, not a physical road-test maximum.

## Fuel model

Petrol uses baseline BSFC 275 g/kWh and density 740 g/L. Diesel uses 225 g/kWh and 835 g/L. Every evaluation chooses the fuel model from the vehicle, including optimization. The shared timing/mixture coefficients are educational assumptions, not a calibrated diesel combustion model.

Operating BSFC applies:
- Part-load factor: 1 + 0.65 × (1 − load)^1.7, with bounded load.
- RPM factor: 1 + 0.12 × (abs(RPM − 2800) / 3000)^1.8.
- Timing efficiency correction and direct fuel-trim multiplier.
- Final BSFC bound: 180–650 g/kWh.

Road-load power = (drag + rolling) × speed / drivetrain efficiency.
Fuel L/h = BSFC × engine kW / fuel density.
L/100 km = fuel L/h / speed km/h × 100.

Cruise is feasible only if gearing gives RPM within idle/redline and engine power can meet road load. An infeasible mode yields null economy.

Combined consumption is 1.08 × (0.35 × urban + 0.40 × suburban + 0.25 × highway) L/100 km. Combined km/L = 100 / combined L/100 km. Urban is 45 km/h in an intermediate gear; suburban/highway are 65/85 km/h in top gear.

## Optimization

Stage 1 searches 324 combinations; Stage 2 searches 1200. Their reference ignition/fuel/gearing/shift axes are preserved. Tyre candidates use stock-relative offsets −2/0/+4 psi, plus +8 psi for Stage 2. For the 30 psi sample, these reproduce the reference 28/30/34/38 psi values.

Each candidate is an independent vehicle clone. Invalid tuning bounds, unreached 100 km/h, infeasible cruise, excessive fuel loss, or excessive slowdown reject it before scoring.

Hard limits:
- candidate km/L ≥ stock km/L × (1 − maximum fuel loss / 100).
- candidate 0–100 time ≤ stock time × (1 + maximum slowdown / 100).

For valid candidates:
- Performance score = (maximum time − time) / (maximum time − minimum time).
- Economy score = (economy − minimum economy) / (maximum economy − minimum economy).
- Equal metric ranges receive score 1, avoiding division by zero.
- Balanced score = normalized performance weight × performance score + normalized economy weight × economy score.

Performance and efficiency select their corresponding score. Ties use acceleration/economy values deterministically; performance uses 0–60 as a secondary tie-breaker. Scores are relative rankings within the candidate set, not probabilities.

Pareto extraction sorts by ascending 0–100 time and descending economy, retaining strictly improving economy. Equal metric pairs share a chart point. This is O(n log n) after candidate simulation, and the tests compare it against the dominance definition.

No valid candidate returns an explicit no-solution result with stock data. Missing baseline 0–100 or an infeasible baseline fuel cycle prevents meaningful constraint comparison, so optimization returns no solution rather than silently relaxing constraints.

## Request and chart lifecycle

The Vite proxy lets development requests use relative `/api` URLs. Built files can instead be served by Flask with the same relative requests.

The frontend locks actions during a request and disables inputs. It reports indeterminate progress while actual calculations run. HTTP/network errors restore controls; a timeout cancels the browser request, though a synchronous server calculation may finish independently.

Chart.js receives numeric x/y pairs for RPM and time. Charts are destroyed before replacement and on unmount. Infeasible fuel values remain null, not zero bars. A maximum-width rule contains canvases during responsive resize.

## Verification coverage

Python tests cover equations, zero preservation, finite numbers, RPM/gear validation, cloning, atomic tuning, reference baselines, physical sensitivity, numerical convergence, fuel types, infeasible cruise, objective ranking, both grids, constraints, Pareto correctness and APIs.

Browser tests exercise desktop manual/stock simulation, both search stages, balanced weights, efficiency search, gear/radius updates, validation errors, failed-request recovery, six painted canvases, narrow/tablet layouts, and Flask serving built assets. Screenshots supplement these assertions.
