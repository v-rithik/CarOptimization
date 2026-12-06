import { FIELD_GROUPS, RESISTANCE_FIELD } from '../fields.js';
import { wheelRadius } from '../data.js';
import { Panel, Tag } from './Shared.jsx';

function Field({ section, field, value, onChange, reference }) {
  const id = section + '-' + field.key;
  const source = reference && String(reference[section]?.[field.key] ?? '') === String(value) ? field.source : 'user';
  return <div className="field">
    <div className="field-label"><label htmlFor={id}>{field.label}</label><Tag source={source} /></div>
    {field.type === 'select'
      ? <select id={id} value={value ?? ''} onChange={e => onChange(section, field.key, e.target.value)}>
        <option value="" disabled>Select…</option>
        {field.options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
      </select>
      : <input id={id} type={field.type} value={value ?? ''} required
        min={field.min} max={field.max} step={field.step}
        onChange={e => onChange(section, field.key, e.target.value)}
        aria-describedby={field.hint ? id + '-hint' : undefined} />}
    {field.hint && <small id={id + '-hint'}>{field.hint}</small>}
  </div>;
}

export default function VehicleForm({ form, reference, onChange, onGearChange, curveText, onCurveChange, busy }) {
  const radius = wheelRadius(form.wheels);
  return <Panel id="vehicle-specifications" title="1. Vehicle specifications"
    description="Load the reference Omni or enter your own specifications. Calculated results depend on these inputs.">
    <fieldset className="input-fieldset" disabled={busy}>
      {FIELD_GROUPS.map(group => <fieldset className="form-group" key={group.section}>
        <legend>{group.title}</legend>
        <div className="field-grid">{group.fields.map(field =>
          <Field key={field.key} section={group.section} field={field}
            value={form[group.section][field.key]} onChange={onChange} reference={reference} />)}
          {group.section === 'aerodynamics' && <Field section="resistance" field={RESISTANCE_FIELD}
            value={form.resistance.rolling_resistance_coeff} onChange={onChange} reference={reference} />}
          {group.section === 'wheels' && <div className="field">
            <div className="field-label"><label htmlFor="wheel-radius">Computed wheel radius (m)</label><Tag source="model" /></div>
            <output id="wheel-radius" className="computed-value">{radius === null ? 'Enter tyre dimensions' : radius.toFixed(4)}</output>
            <small>ISO tyre sizing; the backend verifies this calculation</small>
          </div>}
        </div>
        {group.section === 'transmission' && <div className="gear-section">
          <p className="field-caption">Forward gear ratios</p>
          <div className="gear-grid">{form.transmission.gear_ratios.map((value, index) =>
            <div className="field" key={index}><label htmlFor={'gear-' + (index + 1)}>Gear {index + 1} ratio</label>
              <input id={'gear-' + (index + 1)} type="number" min="0.05" max="20" step="0.001"
                value={value} onChange={e => onGearChange(index, e.target.value)} required />
            </div>)}</div>
        </div>}
      </fieldset>)}
      <details className="optional-data">
        <summary>Optional measured torque curve</summary>
        <label htmlFor="torque-curve">Torque points as JSON: [[RPM, torque in Nm], …]</label>
        <textarea id="torque-curve" value={curveText} onChange={e => onCurveChange(e.target.value)}
          rows="4" placeholder="Leave empty to use the modelled torque curve" />
        <small>At least three distinct RPM points, within idle and redline. Supply your own measurements.</small>
      </details>
    </fieldset>
    {reference?.provenance_and_scientific_notes && <details className="optional-data provenance">
      <summary>Reference dataset notes and assumptions</summary>
      <dl>{Object.entries(reference.provenance_and_scientific_notes).map(([key, value]) =>
        <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{value}</dd></div>)}</dl>
    </details>}
  </Panel>;
}
