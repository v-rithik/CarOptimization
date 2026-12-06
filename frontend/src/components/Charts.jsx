import { useEffect, useMemo, useRef } from 'react';
import Chart from 'chart.js/auto';
import { Panel } from './Shared.jsx';

const COLORS = { stock: '#f59e0b', rec: '#10b981', rpm: '#38bdf8',
  gear: '#fb7185', frontier: '#22d3ee', perf: '#f87171', eco: '#60a5fa' };
const axis = text => ({ title: { display: true, text, color: '#94a3b8' },
  ticks: { color: '#94a3b8' }, grid: { color: 'rgba(148,163,184,.13)' } });
const xy = (xs = [], ys = []) => xs.map((x, i) => ({ x, y: ys[i] }));
const series = (label, data, color, extra = {}) => ({
  label, data, borderColor: color, backgroundColor: color, borderWidth: 2,
  pointRadius: 0, tension: 0.1, ...extra,
});
const options = (xLabel, yLabel) => ({
  responsive: true, maintainAspectRatio: false, animation: false,
  interaction: { mode: 'nearest', intersect: false },
  scales: { x: { type: 'linear', ...axis(xLabel) }, y: axis(yLabel) },
  plugins: { legend: { labels: { color: '#e2e8f0', boxWidth: 12, padding: 14 } } },
});

function ChartBox({ title, caption, configuration, tall = false }) {
  const canvas = useRef(null);
  useEffect(() => {
    const chart = new Chart(canvas.current, configuration);
    return () => chart.destroy();
  }, [configuration]);
  return <article className="chart-box"><h3>{title}</h3>{caption && <p>{caption}</p>}
    <div className={'canvas-wrapper ' + (tall ? 'tall' : '')}>
      <canvas ref={canvas} role="img" aria-label={title}>Numerical comparisons are available in the results tables.</canvas>
    </div>
  </article>;
}

export default function Charts({ result }) {
  const charts = useMemo(() => {
    const stock = result.stock;
    const recommended = result.recommended;
    const sc = stock.engine_curves || {};
    const rc = recommended?.engine_curves || {};
    const st = stock.telemetry || {};
    const rt = recommended?.telemetry || {};
    const engineChart = (key, unit, recColor) => ({
      type: 'line',
      data: { datasets: [
        series('Stock ' + unit, xy(sc.rpm, sc[key]), COLORS.stock),
        series('Configured ' + unit, xy(rc.rpm, rc[key]), recColor, { borderDash: [5, 4] }),
      ] },
      options: options('Engine speed (RPM)', unit),
    });
    const speedChart = { type: 'line', data: { datasets: [
      series('Stock speed', xy(st.time_sec, st.speed_kmh), COLORS.stock),
      series('Configured speed', xy(rt.time_sec, rt.speed_kmh), COLORS.rec),
    ] }, options: options('Elapsed time (s)', 'Speed (km/h)') };
    const telemetry = recommended ? rt : st;
    const rpmOptions = options('Elapsed time (s)', 'Engine speed (RPM)');
    rpmOptions.scales.y1 = { ...axis('Gear'), position: 'right',
      min: 0, max: Math.max(...(telemetry.gear || [1])) + 0.5,
      ticks: { color: COLORS.gear, stepSize: 1 }, grid: { drawOnChartArea: false } };
    const rpmChart = { type: 'line', data: { datasets: [
      series('Engine RPM', xy(telemetry.time_sec, telemetry.rpm), COLORS.rpm, { yAxisID: 'y' }),
      series('Engaged gear', xy(telemetry.time_sec, telemetry.gear), COLORS.gear, { yAxisID: 'y1', stepped: true }),
    ] }, options: rpmOptions };
    const point = candidate => {
      const metrics = candidate?.metrics;
      return metrics?.time_0_100_sec == null || metrics?.combined_km_per_liter == null ? []
        : [{ x: metrics.time_0_100_sec, y: metrics.combined_km_per_liter }];
    };
    const valid = (result.all_evaluated_summary || []).filter(item =>
      !item.violates_constraints && item.time_0_100_sec != null && item.combined_km_per_liter != null)
      .map(item => ({ x: item.time_0_100_sec, y: item.combined_km_per_liter }));
    const frontier = (result.pareto_front || []).flatMap(point);
    const scatter = {
      type: 'scatter',
      data: { datasets: [
        series('Valid grid candidates', valid, 'rgba(148,163,184,.35)', { pointRadius: 2, borderWidth: 0 }),
        series('Pareto frontier', frontier, COLORS.frontier,
          { type: 'line', showLine: true, pointRadius: 4, tension: 0, borderDash: [4, 3] }),
        series('Stock baseline', point(stock), COLORS.stock, { pointRadius: 7 }),
        series('Configuration', point(recommended), COLORS.rec, { pointRadius: 8 }),
        series('Best performance', point(result.best_performance), COLORS.perf, { pointRadius: 5 }),
        series('Best economy', point(result.best_efficiency), COLORS.eco, { pointRadius: 5 }),
      ] },
      options: options('0–100 time (s) · lower is faster', 'Combined economy (km/L) · higher is better'),
    };
    const modes = ['urban_45kmh', 'suburban_65kmh', 'highway_85kmh'];
    const fuelOptions = options('', 'Fuel economy (km/L)');
    fuelOptions.scales.x = { ...axis('Operating mode'), type: 'category' };
    const fuel = { type: 'bar', data: {
      labels: ['Urban · 45 km/h', 'Suburban · 65 km/h', 'Highway · 85 km/h'],
      datasets: [
        { label: 'Stock economy', data: modes.map(mode => stock.fuel_breakdown?.[mode]?.km_per_liter ?? null),
          backgroundColor: COLORS.stock, borderRadius: 4 },
        { label: 'Configured economy', data: modes.map(mode => recommended?.fuel_breakdown?.[mode]?.km_per_liter ?? null),
          backgroundColor: COLORS.rec, borderRadius: 4 },
      ],
    }, options: fuelOptions };
    return [engineChart('torque_nm', 'Torque (Nm)', COLORS.rec),
      engineChart('power_ps', 'Power (PS)', COLORS.rpm), speedChart, rpmChart, scatter, fuel];
  }, [result]);

  return <Panel id="charts" title="3. Engineering charts & trade-off analysis"
    description="Hover for values and use chart legends to show or hide datasets. Tables provide the numerical comparisons.">
    <div className="chart-grid">
      <ChartBox title="Engine torque vs RPM" configuration={charts[0]} />
      <ChartBox title="Engine power vs RPM" configuration={charts[1]} />
      <ChartBox title="Acceleration: speed vs time" configuration={charts[2]} />
      <ChartBox title="Engine RPM & gear progression" configuration={charts[3]} />
    </div>
    <ChartBox title="Performance vs efficiency · Pareto frontier" configuration={charts[4]} tall
      caption="A frontier point cannot improve one objective without sacrificing the other within this grid. Single simulations have no search frontier." />
    <ChartBox title="Fuel economy by operating mode" configuration={charts[5]}
      caption="Steady-speed BSFC estimates. Infeasible modes have no bar; they are not represented as zero economy." />
  </Panel>;
}
