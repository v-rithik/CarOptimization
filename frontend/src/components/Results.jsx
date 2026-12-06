import { formatted, metricChange } from '../data.js';
import { Panel, Notice } from './Shared.jsx';
import Charts from './Charts.jsx';

export const METRICS = [
  { key: 'time_0_100_sec', label: '0–100 km/h acceleration', unit: 's', lower: true },
  { key: 'time_0_60_sec', label: '0–60 km/h acceleration', unit: 's', lower: true },
  { key: 'combined_km_per_liter', label: 'Combined fuel economy', unit: 'km/L' },
  { key: 'power_ps', label: 'Peak modelled crankshaft power', unit: 'PS' },
  { key: 'torque_nm', label: 'Peak engine torque', unit: 'Nm' },
  { key: 'top_speed_kmh', label: 'Terminal speed estimate', unit: 'km/h' },
];
const PARAMETERS = [
  ['ignition_timing_deg', 'Ignition adjustment', '°'],
  ['fuel_trim_pct', 'Fuel trim', '%'],
  ['effective_final_drive', 'Effective final-drive ratio', ''],
  ['effective_shift_rpm', 'Applied shift threshold', 'RPM'],
  ['tyre_pressure_psi', 'Tyre pressure', 'psi'],
];

function Change({ before, after, lower = false, unit = '' }) {
  const change = metricChange(before, after, lower);
  if (!change) return <span className="neutral">N/A</span>;
  const tone = change.neutral ? 'neutral' : change.good ? 'good' : 'bad';
  return <span className={tone}>
    {change.delta >= 0 ? '+' : ''}{formatted(change.delta)} {unit}
    <small>{formatted(Math.abs(change.improvement), 1)}% {change.neutral ? 'change' : change.good ? 'better' : 'worse'}</small>
  </span>;
}

function Comparison({ stock, recommended }) {
  const rows = [...METRICS, { key: 'combined_liters_per_100km', label: 'Combined consumption', unit: 'L/100 km', lower: true }];
  return <div className="table-section"><h3>Detailed stock vs configuration comparison</h3>
    <div className="table-scroll"><table>
      <thead><tr><th>Parameter / metric</th><th>Stock</th><th>Configuration</th><th>Change</th></tr></thead>
      <tbody>
        {rows.map(row => <tr key={row.key}><th scope="row">{row.label}</th>
          <td>{formatted(stock.metrics[row.key])} {row.unit}</td>
          <td>{formatted(recommended?.metrics[row.key])} {row.unit}</td>
          <td><Change before={stock.metrics[row.key]} after={recommended?.metrics[row.key]} lower={row.lower} unit={row.unit} /></td></tr>)}
        {PARAMETERS.map(([key, label, unit]) => <tr key={key}><th scope="row">{label}</th>
          <td>{formatted(stock.parameters[key], key.includes('rpm') ? 0 : 2)} {unit}</td>
          <td>{formatted(recommended?.parameters[key], key.includes('rpm') ? 0 : 2)} {unit}</td>
          <td>{recommended ? formatted(recommended.parameters[key] - stock.parameters[key]) + ' ' + unit : 'N/A'}</td></tr>)}
      </tbody>
    </table></div>
  </div>;
}

function RankedConfigurations({ configurations }) {
  return <div className="table-section"><h3>Top five valid tuning configurations</h3>
    <p className="hint">Sorted by objective score after hard constraint filtering.</p>
    {!configurations?.length ? <p className="empty-state">No ranked configurations are available for this result.</p>
      : <div className="table-scroll"><table className="ranked-table">
        <thead><tr>{['Rank', 'Score', '0–100', '0–60', 'Economy', 'Ignition', 'Fuel trim', 'Final drive', 'Shift RPM', 'Tyre pressure']
          .map(title => <th key={title}>{title}</th>)}</tr></thead>
        <tbody>{configurations.map((item, index) => <tr key={index}>
          <th scope="row"><span className={'rank-badge ' + (index === 0 ? 'first' : '')}>#{index + 1}</span></th>
          <td>{formatted(item.score * 100, 1)}%</td><td>{formatted(item.metrics.time_0_100_sec)} s</td>
          <td>{formatted(item.metrics.time_0_60_sec)} s</td><td>{formatted(item.metrics.combined_km_per_liter)} km/L</td>
          <td>{formatted(item.parameters.ignition_timing_deg, 1)}°</td><td>{formatted(item.parameters.fuel_trim_pct, 1)}%</td>
          <td>{formatted(item.parameters.effective_final_drive, 3)}</td><td>{item.parameters.effective_shift_rpm}</td>
          <td>{formatted(item.parameters.tyre_pressure_psi, 1)} psi</td>
        </tr>)}</tbody>
      </table></div>}
  </div>;
}

export default function Results({ result, stale }) {
  const stock = result.stock;
  const recommended = result.recommended;
  const isSearch = result.mode === 'optimization';
  return <>
    <Panel id="results" title={'Results · ' + result.vehicle_name}
      description={isSearch ? 'Stock baseline compared with the recommended grid configuration.' : 'Stock baseline compared with your simulated configuration.'}>
      {stale && <Notice type="warning" message="Inputs have changed. Run another calculation to refresh these results." />}
      {result.status === 'no_feasible_solution' && <Notice type="warning" message={result.message} />}
      <div className="result-badges">
        <span className="badge">{isSearch ? 'Stage ' + result.stage : 'Single simulation'}</span>
        <span className="badge accent">{isSearch ? result.objective : 'Stock vs configured'}</span>
        <span className="badge">{result.evaluated_count} evaluated{isSearch ? ' · ' + result.valid_count + ' valid' : ''}</span>
        {result.elapsed_seconds != null && <span className="badge">{formatted(result.elapsed_seconds, 1)} s search</span>}
      </div>
      <div className="scorecards">{METRICS.map(metric => <article className="scorecard" key={metric.key}>
        <h3>{metric.label}</h3>
        <div className="metric-value">{formatted(recommended?.metrics[metric.key])} <span>{metric.unit}</span></div>
        <Change before={stock.metrics[metric.key]} after={recommended?.metrics[metric.key]} lower={metric.lower} unit={metric.unit} />
        <p className="stock-value">Stock: {formatted(stock.metrics[metric.key])} {metric.unit}</p>
        {metric.key === 'combined_km_per_liter' && <small>Stock consumption: {formatted(stock.metrics.combined_liters_per_100km)} L/100 km</small>}
        {metric.key === 'power_ps' && <small>Stock output at rated RPM: {formatted(stock.metrics.rated_power_ps)} PS</small>}
      </article>)}</div>
      <aside className="explanation"><h3>{isSearch ? 'Why this configuration?' : 'Simulation interpretation'}</h3>
        <p>{result.why_this_configuration || result.message}</p></aside>
      <p className="hint">Terminal speed is a separate top-gear equilibrium estimate. The timed run only continues about one second beyond 100 km/h.
        Unreached milestones and infeasible fuel modes display N/A.</p>
      <Comparison stock={stock} recommended={recommended} />
      <RankedConfigurations configurations={result.top_5} />
    </Panel>
    <Charts result={result} />
  </>;
}
