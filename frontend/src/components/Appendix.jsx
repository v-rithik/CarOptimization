import { Panel } from './Shared.jsx';

const EQUATIONS = [
  ['Aerodynamic drag', 'F_drag = 0.5 × ρ × Cd × A × v²', 'Air density is 1.225 kg/m³. Drag increases with the square of speed.'],
  ['Rolling resistance', 'F_roll = Crr × √clamp(P₀ / P, 0.5, 2) × m × g', 'Pressure correction is bounded. Tyre-pressure safety is not assessed by this equation.'],
  ['Wheel tractive force', 'F_drive = min(T × gear × final_drive × η / r, traction_limit)', 'Torque is multiplied by gearing and reduced by drivetrain losses and available tyre grip.'],
  ['Effective mass and acceleration', 'm_eff = m × [1 + clamp(0.04 + 0.0018 R², 0.04, 0.35)]', 'a = (F_drive − F_drag − F_roll) / m_eff. Rotational inertia adds apparent mass.'],
  ['Power and fuel consumption', 'P_kW = T_Nm × RPM / 9550; fuel_L/h = BSFC × P_kW / density', 'BSFC varies with load, RPM, ignition and mixture. The composite cycle is 35% urban, 40% suburban and 25% highway, with an 8% overhead.'],
  ['Pareto dominance', 'A dominates B when time_A ≤ time_B and economy_A ≥ economy_B', 'At least one inequality must be strict. Equivalent metric pairs share one frontier chart point.'],
];

export default function Appendix() {
  return <Panel id="mathematical-appendix" title="4. Mathematical model & methodology"
    description="The equations used by the Python model, with assumptions stated explicitly.">
    <div className="math-grid">{EQUATIONS.map(([title, equation, note]) => <article className="math-card" key={title}>
      <h3>{title}</h3><code>{equation}</code><p>{note}</p>
    </article>)}</div>
    <details className="optional-data"><summary>Simulation assumptions and interpretation</summary>
      <ul className="assumption-list">
        <li>Straight-line motion on level dry asphalt; standard gravity 9.80665 m/s² and tyre friction coefficient 0.88.</li>
        <li>FWD, RWD and AWD use driven-mass fractions 0.52, 0.62 and 1.0. These are fixed assumptions.</li>
        <li>Velocity integration uses 0.05 s steps. Distance uses the updated speed. Gear shifts interrupt driving force for 0.25 s.</li>
        <li>The modelled torque curve uses catalogue anchors and interpolation. Tuning response coefficients are educational assumptions.</li>
        <li>Fuel results use three constant-speed operating modes, not a measured transient driving trace.</li>
        <li>Optimization requires a reachable stock 0–100 milestone and feasible reference cruise modes.</li>
        <li>Temperature, altitude, road gradients, cornering, suspension, emissions, thermal durability and turbo lag are not modelled.</li>
      </ul>
    </details>
  </Panel>;
}
