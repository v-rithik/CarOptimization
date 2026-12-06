import { useEffect, useRef, useState } from 'react';
import { apiRequest } from './api.js';
import { emptyVehicle, formFromVehicle, buildVehiclePayload, numericTuning, resizedRatios } from './data.js';
import VehicleForm from './components/VehicleForm.jsx';
import TuningPanel from './components/TuningPanel.jsx';
import Results from './components/Results.jsx';
import Appendix from './components/Appendix.jsx';
import { Notice, Tag } from './components/Shared.jsx';

const DEFAULT_TUNING = { ignition_timing_deg: '0', fuel_trim_pct: '0',
  final_drive_multiplier: '1', shift_rpm_delta: '0', tyre_pressure_psi: '30' };

export default function App() {
  const [form, setForm] = useState(emptyVehicle);
  const [reference, setReference] = useState(null);
  const [curveText, setCurveText] = useState('');
  const [tuning, setTuning] = useState(DEFAULT_TUNING);
  const [settings, setSettings] = useState({ stage: 1, objective: 'performance',
    perf_weight: 0.7, eff_weight: 0.3, max_fuel_loss_pct: 10, max_perf_loss_pct: 15 });
  const [options, setOptions] = useState(null);
  const [busy, setBusy] = useState('loading');
  const [notice, setNotice] = useState(null);
  const [results, setResults] = useState(null);
  const [stale, setStale] = useState(false);
  const inProgress = useRef(false);
  const activeController = useRef(null);

  function applyReference(data) {
    setReference(data);
    setForm(formFromVehicle(data));
    setCurveText(data.engine.torque_curve_points ? JSON.stringify(data.engine.torque_curve_points, null, 2) : '');
    setTuning({ ...DEFAULT_TUNING, tyre_pressure_psi: String(data.wheels.tyre_pressure_psi) });
    setResults(null);
    setStale(false);
  }

  useEffect(() => {
    const controller = new AbortController();
    async function initialize() {
      try {
        const responses = await Promise.all([
          apiRequest('/api/sample-vehicle', undefined, controller.signal),
          apiRequest('/api/options', undefined, controller.signal),
        ]);
        if (!controller.signal.aborted) {
          applyReference(responses[0].data);
          setOptions(responses[1].data);
        }
      } catch (error) {
        if (error.name !== 'AbortError') setNotice({ type: 'danger', message: error.message });
      } finally { if (!controller.signal.aborted) setBusy(''); }
    }
    initialize();
    return () => { controller.abort(); activeController.current?.abort(); };
  }, []);

  function changeField(section, key, value) {
    setForm(previous => {
      const next = { ...previous, [section]: { ...previous[section], [key]: value } };
      if (key === 'num_gears') next.transmission.gear_ratios = resizedRatios(previous.transmission.gear_ratios, Number(value));
      return next;
    });
    if (section === 'wheels' && key === 'tyre_pressure_psi') {
      setTuning(previous => ({ ...previous, tyre_pressure_psi: value }));
    }
    setStale(true);
  }

  function changeGear(index, value) {
    setForm(previous => ({ ...previous, transmission: { ...previous.transmission,
      gear_ratios: previous.transmission.gear_ratios.map((ratio, i) => i === index ? value : ratio) } }));
    setStale(true);
  }

  async function runAction(action) {
    if (inProgress.current || busy) return;
    inProgress.current = true;
    const controller = new AbortController();
    activeController.current = controller;
    let timedOut = false;
    const timeout = setTimeout(() => { timedOut = true; controller.abort(); }, 120000);
    setBusy(action);
    setNotice(null);
    try {
      if (action === 'reference') {
        const response = await apiRequest('/api/sample-vehicle', undefined, controller.signal);
        applyReference(response.data);
        setNotice({ type: 'success', message: 'Reference Omni specifications loaded.' });
        return;
      }
      const payload = buildVehiclePayload(form, curveText, reference);
      if (action === 'validate') {
        const response = await apiRequest('/api/validate', payload, controller.signal);
        setNotice({ type: 'success', message: 'Vehicle inputs are valid.', details: response.warnings });
        return;
      }
      const response = await apiRequest(action === 'optimize' ? '/api/optimize' : '/api/simulate',
        action === 'optimize' ? { vehicle_data: payload, ...settings }
          : { vehicle_data: payload, tuning: action === 'stock' ? {} : numericTuning(tuning) },
        controller.signal);
      setResults(response);
      setStale(false);
      setNotice({ type: response.status === 'no_feasible_solution' ? 'warning' : 'success',
        message: response.status === 'no_feasible_solution' ? response.message
          : action === 'optimize' ? 'Optimization complete: ' + response.valid_count + ' valid configurations.'
            : 'Simulation complete.',
        details: response.warnings || [] });
      requestAnimationFrame(() => document.getElementById('results')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    } catch (error) {
      if (error.name !== 'AbortError' || timedOut) setNotice({ type: 'danger',
        message: timedOut ? 'The request timed out. Check the backend terminal before trying again.' : error.message,
        details: error.errors || [] });
    } finally {
      clearTimeout(timeout);
      setBusy('');
      inProgress.current = false;
      activeController.current = null;
    }
  }

  const count = options?.stages.find(stage => stage.id === settings.stage)?.combination_count
    ?? (settings.stage === 1 ? 324 : 1200);
  const steps = [{ label: 'Vehicle setup', anchor: 'vehicle-specifications' },
    { label: 'Tuning & constraints', anchor: 'tuning' }, { label: 'Simulation & optimization', anchor: 'tuning' },
    { label: 'Trade-off analysis', anchor: 'charts' }];

  return <>
    <header className="top-nav"><div className="header-inner">
      <div className="branding"><span className="eyebrow">CSE MINI PROJECT · VEHICLE LAB</span>
        <h1>Vehicle Tuning & Simulation</h1><p>Physics-based decision support and multi-objective optimization</p></div>
      <div className="header-actions">
        <button className="button outline" disabled={!!busy} onClick={() => runAction('reference')}>Load sample vehicle</button>
        <button className="button secondary" disabled={!!busy} onClick={() => runAction('validate')}>Validate inputs</button>
      </div>
    </div></header>
    <main className="main-container">
      <section className="methodology" aria-label="Methodology notice">
        <span className="info-icon" aria-hidden="true">i</span><div>
          <strong>Educational engineering simulation</strong>
          <p>Results come from simplified Newtonian mechanics, gearing, and BSFC models.
            They are estimates for study and comparison; physical ECU calibration and manufacturer safety limits require independent verification.</p>
          <div className="source-legend"><Tag source="ref" /><Tag source="model" /><Tag source="assumed" /><Tag source="user" /></div>
        </div>
      </section>
      <nav className="workflow" aria-label="Dashboard workflow">{steps.map((step, index) =>
        <a key={step.label} href={'#' + step.anchor} className={index < (results ? 4 : busy && busy !== 'loading' ? 3 : 2) ? 'active' : ''}>
          <span>{index + 1}</span>{step.label}</a>)}</nav>
      {notice && <Notice {...notice} onDismiss={() => setNotice(null)} />}
      <VehicleForm form={form} reference={reference} onChange={changeField} onGearChange={changeGear}
        curveText={curveText} onCurveChange={value => { setCurveText(value); setStale(true); }} busy={!!busy} />
      <TuningPanel tuning={tuning} settings={settings} options={options} busy={!!busy}
        onTuningChange={(key, value) => { setTuning(previous => ({ ...previous, [key]: value })); setStale(true); }}
        onSettingsChange={changes => { setSettings(previous => ({ ...previous, ...changes })); setStale(true); }}
        onAction={runAction} />
      {busy && <div className="processing" role="status" aria-live="polite">
        <span className="spinner" aria-hidden="true" /><div><strong>{
          busy === 'optimize' ? 'Searching ' + count + ' tuning configurations…'
            : busy === 'loading' || busy === 'reference' ? 'Loading reference data…'
              : busy === 'validate' ? 'Checking vehicle inputs…' : 'Calculating vehicle performance…'
        }</strong><p>Results will appear when the calculation completes.</p></div>
      </div>}
      {results && <Results result={results} stale={stale} />}
      <Appendix />
    </main>
    <footer className="footer"><strong>Vehicle Tuning Decision Support & Optimization System</strong>
      <p>College CSE mini project · React + Python · Deterministic engineering models</p>
      <p>Reference specifications, assumptions, and model predictions are identified separately.</p></footer>
  </>;
}
