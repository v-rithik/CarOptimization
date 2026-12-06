import { Panel } from './Shared.jsx';

const MANUAL_FIELDS = [
  ['ignition_timing_deg', 'Ignition adjustment (°)', -4, 6, 0.5],
  ['fuel_trim_pct', 'Fuel trim (%)', -8, 10, 0.5],
  ['final_drive_multiplier', 'Final-drive multiplier', 0.8, 1.2, 0.01],
  ['shift_rpm_delta', 'Shift adjustment (RPM)', -1000, 1000, 50],
  ['tyre_pressure_psi', 'Tuned tyre pressure (psi)', 20, 50, 0.5],
];

export default function TuningPanel({ tuning, settings, options, busy, onTuningChange, onSettingsChange, onAction, fieldErrors = {} }) {
  const stages = options?.stages || [{ id: 1, label: 'Mild calibration', combination_count: 324 },
    { id: 2, label: 'Extended calibration', combination_count: 1200 }];
  return <Panel id="tuning" title="2. Tuning, objectives & constraints"
    description="Compare a manual configuration or search the stage grid for a recommendation.">
    <fieldset className="input-fieldset" disabled={busy}>
      <div className="tuning-grid">
        <fieldset className="choice-group"><legend>Tuning stage</legend>
          {stages.map(stage => <label key={stage.id} className={'radio-card ' + (settings.stage === stage.id ? 'selected' : '')}>
            <input type="radio" name="stage" value={stage.id} checked={settings.stage === stage.id}
              onChange={() => onSettingsChange({ stage: stage.id })} />
            <span><strong>Stage {stage.id}: {stage.label}</strong>
              <small>{stage.combination_count} configurations · {stage.id === 1
                ? 'Ignition up to +3°, gearing ±4%, shifts ±150 RPM'
                : 'Ignition up to +4°, gearing ±8%, shifts ±300 RPM'}</small></span>
          </label>)}
          <p className="hint">Pressure candidates are relative to your stock pressure. Model limits do not certify mechanical safety.</p>
        </fieldset>
        <fieldset className="choice-group"><legend>Optimization objective</legend>
          {[['performance', 'Maximum performance', 'Minimize 0–100 time; use 0–60 time to break ties.'],
            ['efficiency', 'Maximum fuel efficiency', 'Maximize combined km/L within both constraints.'],
            ['balanced', 'Balanced performance + efficiency', 'Weight normalized acceleration and economy scores.']]
            .map(([key, label, description]) => <label key={key} className={'radio-card ' + (settings.objective === key ? 'selected' : '')}>
              <input type="radio" name="objective" value={key} checked={settings.objective === key}
                onChange={() => onSettingsChange({ objective: key })} />
              <span><strong>{label}</strong><small>{description}</small></span>
            </label>)}
          {settings.objective === 'balanced' && <div className="slider-field">
            <label htmlFor="performance-weight">Performance {Math.round(settings.perf_weight * 100)}% / Economy {Math.round(settings.eff_weight * 100)}%</label>
            <input id="performance-weight" type="range" min="10" max="90" step="5" value={settings.perf_weight * 100}
              onChange={e => { const value = Number(e.target.value) / 100; onSettingsChange({ perf_weight: value, eff_weight: 1 - value }); }} />
            <div className="slider-endpoints"><span>More economy</span><span>More performance</span></div>
          </div>}
        </fieldset>
        <div className="limits"><h3>Operational limits</h3>
          <div className="slider-field">
            <label htmlFor="fuel-loss">Maximum fuel economy loss <strong>{settings.max_fuel_loss_pct}%</strong></label>
            <input id="fuel-loss" type="range" min="0" max="25" value={settings.max_fuel_loss_pct}
              onChange={e => onSettingsChange({ max_fuel_loss_pct: Number(e.target.value) })} />
            <small>Candidates below the allowed stock-relative economy are rejected.</small>
          </div>
          <div className="slider-field">
            <label htmlFor="performance-loss">Maximum acceleration slowdown <strong>{settings.max_perf_loss_pct}%</strong></label>
            <input id="performance-loss" type="range" min="0" max="30" value={settings.max_perf_loss_pct}
              onChange={e => onSettingsChange({ max_perf_loss_pct: Number(e.target.value) })} />
            <small>Candidates exceeding the allowed 0–100 time are rejected.</small>
          </div>
          <p className="hint">Scores compare candidates in this search. They are not confidence percentages.</p>
        </div>
      </div>
      <div className="manual-tuning"><h3>Manual tuning controls</h3>
        <p>These settings apply to <strong>Simulate tuning</strong>. Optimization searches its own stage grid.</p>
        <div className="manual-grid">{MANUAL_FIELDS.map(([key, label, min, max, step]) => {
          const error = fieldErrors['tuning.' + key];
          const inputId = 'tuning-' + key;
          return <div className={'field' + (error ? ' field-invalid' : '')} key={key}>
            <label htmlFor={inputId}>{label}</label>
            <input id={inputId} type="number" min={min} max={max} step={step}
              value={tuning[key]} onChange={e => onTuningChange(key, e.target.value)}
              aria-invalid={error ? 'true' : undefined}
              aria-describedby={error ? inputId + '-error' : undefined} />
            {error && <span id={inputId + '-error'} className="field-error" role="alert">{error}</span>}
          </div>;
        })}</div>
      </div>
      <div className="simulation-actions">
        <button className="button primary" onClick={() => onAction('optimize')}>Run grid search optimization</button>
        <button className="button secondary" onClick={() => onAction('tuned')}>Simulate tuning</button>
        <button className="button outline" onClick={() => onAction('stock')}>Simulate stock baseline</button>
      </div>
    </fieldset>
  </Panel>;
}
