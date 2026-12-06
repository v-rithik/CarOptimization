import { useEffect, useRef, useState } from 'react';
import { apiRequest } from './api.js';
import {
  emptyVehicle,
  formFromVehicle,
  resizedRatios,
  validateAndBuildVehiclePayload,
  validateAndBuildTuning,
  fieldErrorSummary,
} from './data.js';
import VehicleForm from './components/VehicleForm.jsx';
import TuningPanel from './components/TuningPanel.jsx';
import Results from './components/Results.jsx';
import Appendix from './components/Appendix.jsx';
import { Notice, Tag } from './components/Shared.jsx';

const DEFAULT_TUNING = { ignition_timing_deg: '0', fuel_trim_pct: '0',
  final_drive_multiplier: '1', shift_rpm_delta: '0', tyre_pressure_psi: '30' };

export default function App() {
  const [form, setForm] = useState(emptyVehicle);
  const [samples, setSamples] = useState([]);
  const [selectedSampleId, setSelectedSampleId] = useState('');
  const [reference, setReference] = useState(null);
  const [curveText, setCurveText] = useState('');
  const [tuning, setTuning] = useState(DEFAULT_TUNING);
  const [settings, setSettings] = useState({ stage: 1, objective: 'performance',
    perf_weight: 0.7, eff_weight: 0.3, max_fuel_loss_pct: 10, max_perf_loss_pct: 15 });
  const [options, setOptions] = useState(null);
  const [busy, setBusy] = useState('loading');
  const [notice, setNotice] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [results, setResults] = useState(null);
  const [stale, setStale] = useState(false);
  const inProgress = useRef(false);
  const activeController = useRef(null);

  function applyReference(data) {
    setReference(data);
    setForm(formFromVehicle(data));
    setCurveText(data.engine.torque_curve_points ? JSON.stringify(data.engine.torque_curve_points, null, 2) : '');
    setTuning({ ...DEFAULT_TUNING, tyre_pressure_psi: String(data.wheels.tyre_pressure_psi) });
    setFieldErrors({});
    setResults(null);
    setStale(false);
  }

  useEffect(() => {
    const controller = new AbortController();
    async function initialize() {
      try {
        const [samplesResponse, optionsResponse] = await Promise.all([
          apiRequest('/api/sample-vehicles', undefined, controller.signal),
          apiRequest('/api/options', undefined, controller.signal),
        ]);
        if (!controller.signal.aborted) {
          const vehicleList = samplesResponse.vehicles || [];
          setSamples(vehicleList);
          const defaultSample = vehicleList.find(item => item.id === samplesResponse.default_id) || vehicleList[0];
          if (defaultSample) {
            setSelectedSampleId(defaultSample.id);
            applyReference(defaultSample.data);
          }
          setOptions(optionsResponse.data);
        }
      } catch (error) {
        if (error.name !== 'AbortError') setNotice({ type: 'danger', message: error.message });
      } finally { if (!controller.signal.aborted) setBusy(''); }
    }
    initialize();
    return () => { controller.abort(); activeController.current?.abort(); };
  }, []);

  function clearFieldErrors(keys) {
    setFieldErrors(previous => {
      let changed = false;
      const next = { ...previous };
      for (const key of keys) {
        if (key in next) {
          delete next[key];
          changed = true;
        }
      }
      return changed ? next : previous;
    });
  }

  function handleSampleChange(sampleId) {
    if (inProgress.current || busy) return;
    if (sampleId === 'custom') {
      setSelectedSampleId('custom');
      setReference(null);
      setForm(emptyVehicle());
      setCurveText('');
      setTuning(DEFAULT_TUNING);
      setFieldErrors({});
      setResults(null);
      setStale(false);
      setNotice({
        type: 'info',
        message: 'Custom vehicle selected. Enter your vehicle specifications below.',
      });
      return;
    }
    const selected = samples.find(item => item.id === sampleId);
    if (!selected) return;
    setSelectedSampleId(selected.id);
    applyReference(selected.data);
    setNotice({
      type: 'success',
      message: selected.id === 'maruti_suzuki_omni'
        ? `Reference ${selected.label} specifications loaded.`
        : `${selected.label} demo specifications loaded.`,
    });
  }

  function changeField(section, key, value) {
    setForm(previous => {
      const next = { ...previous, [section]: { ...previous[section], [key]: value } };
      if (key === 'num_gears') next.transmission.gear_ratios = resizedRatios(previous.transmission.gear_ratios, Number(value));
      return next;
    });
    if (section === 'wheels' && key === 'tyre_pressure_psi') {
      setTuning(previous => ({ ...previous, tyre_pressure_psi: value }));
      clearFieldErrors(['tuning.tyre_pressure_psi']);
    }
    const keysToClear = [section + '.' + key];
    if (section === 'wheels') keysToClear.push('wheels.wheel_radius_m');
    if (section === 'engine' && key.endsWith('_rpm')) {
      keysToClear.push('engine.idle_rpm', 'engine.peak_torque_rpm', 'engine.power_rpm', 'engine.redline_rpm');
    }
    if (key === 'num_gears') {
      keysToClear.push('transmission.gear_ratios');
      for (let i = 0; i < 10; i += 1) keysToClear.push('transmission.gear_ratios.' + i);
    }
    clearFieldErrors(keysToClear);
    setStale(true);
  }

  function changeGear(index, value) {
    setForm(previous => ({ ...previous, transmission: { ...previous.transmission,
      gear_ratios: previous.transmission.gear_ratios.map((ratio, i) => i === index ? value : ratio) } }));
    clearFieldErrors(['transmission.gear_ratios.' + index, 'transmission.gear_ratios', 'transmission.num_gears']);
    setStale(true);
  }

  async function runAction(action) {
    if (inProgress.current || busy) return;
    setNotice(null);
    setFieldErrors({});

    const vehicleCheck = validateAndBuildVehiclePayload(form, curveText, reference);
    const tuningCheck = action === 'tuned' ? validateAndBuildTuning(tuning) : { valid: true, tuning: {}, fieldErrors: {} };
    if (!vehicleCheck.valid || !tuningCheck.valid) {
      const combinedErrors = { ...vehicleCheck.fieldErrors, ...tuningCheck.fieldErrors };
      setFieldErrors(combinedErrors);
      setNotice({
        type: 'danger',
        message: 'Please correct the following inputs:',
        details: fieldErrorSummary(combinedErrors),
      });
      return;
    }

    inProgress.current = true;
    const controller = new AbortController();
    activeController.current = controller;
    let timedOut = false;
    const timeout = setTimeout(() => { timedOut = true; controller.abort(); }, 120000);
    setBusy(action);
    try {
      const payload = vehicleCheck.payload;
      if (action === 'validate') {
        const response = await apiRequest('/api/validate', payload, controller.signal);
        setFieldErrors({});
        setNotice({ type: 'success', message: 'Vehicle inputs are valid.', details: response.warnings });
        return;
      }
      const response = await apiRequest(action === 'optimize' ? '/api/optimize' : '/api/simulate',
        action === 'optimize' ? { vehicle_data: payload, ...settings }
          : { vehicle_data: payload, tuning: action === 'stock' ? {} : tuningCheck.tuning },
        controller.signal);
      setFieldErrors({});
      setResults(response);
      setStale(false);
      setNotice({ type: response.status === 'no_feasible_solution' ? 'warning' : 'success',
        message: response.status === 'no_feasible_solution' ? response.message
          : action === 'optimize' ? 'Optimization complete: ' + response.valid_count + ' valid configurations.'
            : 'Simulation complete.',
        details: response.warnings || [] });
      requestAnimationFrame(() => document.getElementById('results')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    } catch (error) {
      if (error.name !== 'AbortError' || timedOut) {
        const incomingFieldErrors = error.fieldErrors || {};
        setFieldErrors(incomingFieldErrors);
        const hasFieldErrors = Object.keys(incomingFieldErrors).length > 0;
        const details = hasFieldErrors
          ? fieldErrorSummary(incomingFieldErrors, error.errors)
          : (error.errors || []);
        setNotice({
          type: 'danger',
          message: timedOut
            ? 'The request timed out. Check the backend terminal before trying again.'
            : (hasFieldErrors ? 'Please correct the following inputs:' : error.message),
          details,
        });
      }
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
      <div className="branding"><span className="eyebrow">CSE MINI PROJECT · P-24</span>
        <h1>CarOptimization</h1><p>Physics-based decision support and multi-objective optimization</p></div>
      <div className="header-actions">
        <div className="sample-selector">
          <label htmlFor="sample-vehicle-select">Sample vehicle</label>
          <select id="sample-vehicle-select" disabled={!!busy || samples.length === 0}
            value={selectedSampleId} onChange={e => handleSampleChange(e.target.value)}>
            {samples.length === 0
              ? <option value="">Loading…</option>
              : <>
                  {samples.map(sample => <option key={sample.id} value={sample.id}>{sample.label}</option>)}
                  <option value="custom">Custom</option>
                </>}
          </select>
        </div>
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
        curveText={curveText} onCurveChange={value => { setCurveText(value); clearFieldErrors(['engine.torque_curve_points']); setStale(true); }}
        busy={!!busy} fieldErrors={fieldErrors} />
      <TuningPanel tuning={tuning} settings={settings} options={options} busy={!!busy}
        onTuningChange={(key, value) => { setTuning(previous => ({ ...previous, [key]: value })); clearFieldErrors(['tuning.' + key]); setStale(true); }}
        onSettingsChange={changes => { setSettings(previous => ({ ...previous, ...changes })); setStale(true); }}
        onAction={runAction} fieldErrors={fieldErrors} />
      {busy && <div className="processing" role="status" aria-live="polite">
        <span className="spinner" aria-hidden="true" /><div><strong>{
          busy === 'optimize' ? 'Searching ' + count + ' tuning configurations…'
            : busy === 'loading' ? 'Loading reference data…'
              : busy === 'validate' ? 'Checking vehicle inputs…' : 'Calculating vehicle performance…'
        }</strong><p>Results will appear when the calculation completes.</p></div>
      </div>}
      {results && <Results result={results} stale={stale} />}
      <Appendix />
    </main>
    <footer className="footer"><strong>CarOptimization</strong>
      <p>College CSE mini project · React + Python · Deterministic engineering models</p>
      <p>Reference specifications, assumptions, and model predictions are identified separately.</p></footer>
  </>;
}
