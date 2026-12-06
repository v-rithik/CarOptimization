import { FIELD_GROUPS, RESISTANCE_FIELD } from './fields.js';

export function emptyVehicle() {
  const data = Object.fromEntries(['vehicle', 'engine', 'transmission', 'wheels', 'aerodynamics', 'resistance']
    .map(section => [section, {}]));
  for (const group of FIELD_GROUPS) for (const field of group.fields) data[group.section][field.key] = '';
  data.transmission.num_gears = '4';
  data.transmission.gear_ratios = ['', '', '', ''];
  data.resistance.rolling_resistance_coeff = '';
  return data;
}

export function formFromVehicle(vehicle) {
  const data = structuredClone(vehicle);
  for (const group of FIELD_GROUPS) for (const field of group.fields) {
    data[group.section][field.key] = String(data[group.section][field.key] ?? '');
  }
  data.resistance.rolling_resistance_coeff = String(data.resistance.rolling_resistance_coeff ?? '');
  data.transmission.gear_ratios = data.transmission.gear_ratios.map(String);
  return data;
}

export function requiredNumber(value, label) {
  if (value === '' || value === null || value === undefined || typeof value === 'boolean'
      || (typeof value === 'string' && !value.trim())) throw new Error(label + ' is required.');
  const number = Number(value);
  if (!Number.isFinite(number)) throw new Error(label + ' must be a finite number.');
  return number;
}

export function wheelRadius(wheels) {
  try {
    const width = requiredNumber(wheels.tyre_width_mm, 'Tyre width');
    const aspect = requiredNumber(wheels.aspect_ratio, 'Aspect ratio');
    const rim = requiredNumber(wheels.rim_diameter_in, 'Rim diameter');
    if (width <= 0 || aspect <= 0 || rim <= 0) return null;
    return Math.round((rim * 0.0254 / 2 + width * aspect / 100 / 1000) * 10000) / 10000;
  } catch { return null; }
}

export function resizedRatios(ratios, count) {
  return Array.from({ length: count }, (_, index) => ratios[index] ?? '');
}

export function buildVehiclePayload(form, curveText = '', reference = null) {
  const data = structuredClone(form);
  for (const group of FIELD_GROUPS) for (const field of group.fields) {
    if (field.type === 'number' || field.key === 'num_gears') {
      data[group.section][field.key] = requiredNumber(form[group.section][field.key], field.label);
    } else {
      data[group.section][field.key] = String(form[group.section][field.key] ?? '').trim();
      if (!data[group.section][field.key]) throw new Error(field.label + ' is required.');
    }
  }
  data.resistance.rolling_resistance_coeff = requiredNumber(
    form.resistance.rolling_resistance_coeff, RESISTANCE_FIELD.label);
  data.transmission.gear_ratios = form.transmission.gear_ratios.map((value, index) =>
    requiredNumber(value, 'Gear ' + (index + 1) + ' ratio'));
  data.wheels.wheel_radius_m = wheelRadius(data.wheels);
  delete data.engine.torque_curve_points;
  if (curveText.trim()) {
    try { data.engine.torque_curve_points = JSON.parse(curveText); }
    catch { throw new Error('Measured torque curve must be valid JSON.'); }
  }
  const notes = { ...(data.provenance_and_scientific_notes || {}) };
  let edited = false;
  for (const section of ['vehicle', 'engine', 'transmission', 'wheels', 'aerodynamics', 'resistance']) {
    for (const [key, value] of Object.entries(data[section])) {
      if (!reference || JSON.stringify(value) !== JSON.stringify(reference[section]?.[key])) {
        notes[section + '.' + key] = 'User-provided or recalculated value; not independently verified.';
        edited = true;
      }
    }
  }
  if (edited) notes.reference_dataset = 'Custom inputs based on an edited reference template; verify external sources.';
  data.provenance_and_scientific_notes = notes;
  return data;
}

export function numericTuning(tuning) {
  return Object.fromEntries(Object.entries(tuning).map(([key, value]) => [key, requiredNumber(value, key)]));
}

export function formatted(value, decimals = 2) {
  return value === null || value === undefined || !Number.isFinite(Number(value)) ? 'N/A' : Number(value).toFixed(decimals);
}

export function metricChange(before, after, lowerBetter = false) {
  if (before == null || after == null || before === 0) return null;
  const delta = after - before;
  const improvement = delta / before * 100 * (lowerBetter ? -1 : 1);
  return { delta, improvement, good: improvement > 0.01, neutral: Math.abs(improvement) <= 0.01 };
}
