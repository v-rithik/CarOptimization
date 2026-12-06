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
  const computedRadius = wheelRadius(data.wheels);
  if (computedRadius !== null) {
    data.wheels.wheel_radius_m = computedRadius;
  } else {
    delete data.wheels.wheel_radius_m;
  }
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

export const TUNING_SPECS = {
  ignition_timing_deg: { label: 'Ignition adjustment (°)', min: -4, max: 6, integer: false },
  fuel_trim_pct: { label: 'Fuel trim (%)', min: -8, max: 10, integer: false },
  final_drive_multiplier: { label: 'Final-drive multiplier', min: 0.8, max: 1.2, integer: false },
  shift_rpm_delta: { label: 'Shift adjustment (RPM)', min: -1000, max: 1000, integer: true },
  tyre_pressure_psi: { label: 'Tuned tyre pressure (psi)', min: 20, max: 50, integer: false },
};

const FIELD_LABEL_MAP = (() => {
  const map = {
    [ 'resistance.' + RESISTANCE_FIELD.key ]: RESISTANCE_FIELD.label,
    'wheels.wheel_radius_m': 'Computed wheel radius (m)',
    'engine.torque_curve_points': 'Measured torque curve',
    'transmission.gear_ratios': 'Forward gear ratios',
    'transmission.base_shift_rpm': 'Base shift RPM',
  };
  for (const group of FIELD_GROUPS) {
    for (const field of group.fields) {
      map[group.section + '.' + field.key] = field.label;
    }
  }
  for (const [key, spec] of Object.entries(TUNING_SPECS)) {
    map['tuning.' + key] = spec.label;
  }
  return map;
})();

export function formatFieldLabel(path) {
  if (FIELD_LABEL_MAP[path]) return FIELD_LABEL_MAP[path];
  const gearMatch = /^transmission\.gear_ratios\.(\d+)$/.exec(path);
  if (gearMatch) return 'Gear ' + (Number(gearMatch[1]) + 1) + ' ratio';
  return path;
}

export function fieldErrorSummary(fieldErrors = {}, fallbackErrors = []) {
  const lines = [];
  const seen = new Set();
  for (const [path, reason] of Object.entries(fieldErrors || {})) {
    const label = formatFieldLabel(path);
    const entry = `${label}: ${reason}`;
    if (!seen.has(entry)) {
      seen.add(entry);
      lines.push(entry);
    }
  }
  if (lines.length === 0) {
    for (const msg of fallbackErrors || []) {
      if (msg && !seen.has(msg)) {
        seen.add(msg);
        lines.push(msg);
      }
    }
  } else {
    for (const msg of fallbackErrors || []) {
      const hasPathPrefix = Object.keys(fieldErrors).some(path =>
        msg.startsWith(path) || (path.startsWith('transmission.gear_ratios.') && msg.startsWith('Gear ')));
      if (msg && !hasPathPrefix && !seen.has(msg)) {
        seen.add(msg);
        lines.push(msg);
      }
    }
  }
  return lines;
}

const BACKEND_NUMBER_RULES = {
  'vehicle.year': { min: 1886, max: 2100, integer: true },
  'vehicle.mass_kg': { min: 0, max: 1000000, strictMin: true },
  'vehicle.driver_mass_kg': { min: 0, max: 100000 },
  'engine.displacement_cc': { min: 0, max: 12000, strictMin: true },
  'engine.cylinders': { min: 1, max: 16, integer: true },
  'engine.stock_power_ps': { min: 0, max: 2000, strictMin: true },
  'engine.peak_torque_nm': { min: 0, max: 3000, strictMin: true },
  'engine.idle_rpm': { min: 400, max: 18000, integer: true, strictMin: true },
  'engine.peak_torque_rpm': { min: 1, max: 18000, integer: true },
  'engine.power_rpm': { min: 1, max: 18000, integer: true },
  'engine.redline_rpm': { min: 1, max: 18000, integer: true },
  'transmission.num_gears': { min: 1, max: 10, integer: true },
  'transmission.final_drive': { min: 0.1, max: 20 },
  'transmission.drivetrain_efficiency': { min: 0.4, max: 0.98, strictMin: true },
  'wheels.tyre_width_mm': { min: 50, max: 450, strictMin: true },
  'wheels.aspect_ratio': { min: 20, max: 120, strictMin: true },
  'wheels.rim_diameter_in': { min: 8, max: 30, strictMin: true },
  'wheels.tyre_pressure_psi': { min: 0, strictMin: true },
  'aerodynamics.drag_coefficient': { min: 0.1, max: 1.5, strictMin: true },
  'aerodynamics.frontal_area_m2': { min: 0.5, max: 8.0, strictMin: true },
  'resistance.rolling_resistance_coeff': { min: 0.002, max: 0.1, strictMin: true },
};

function parseFiniteInput(raw) {
  if (raw === '' || raw === null || raw === undefined || typeof raw === 'boolean'
      || (typeof raw === 'string' && !raw.trim())) {
    return { ok: false, reason: 'Is required.' };
  }
  const num = Number(raw);
  if (!Number.isFinite(num)) {
    return { ok: false, reason: 'Must be a finite number.' };
  }
  return { ok: true, value: num };
}

function checkNumberBounds(path, value, rule) {
  if (!rule) return null;
  if (rule.integer && !Number.isInteger(value)) return 'Must be a whole number.';
  if (rule.min !== undefined) {
    const tooSmall = rule.strictMin ? value <= rule.min : value < rule.min;
    if (tooSmall) return `Must be ${rule.strictMin ? 'greater than' : 'at least'} ${rule.min}.`;
  }
  if (rule.max !== undefined && value > rule.max) return `Must be at most ${rule.max}.`;
  return null;
}

/**
 * Validate and serialize the vehicle form in one pass without short-circuiting.
 * When all values can be serialized to JSON numbers/arrays, defers range/cross-field
 * checks to the authoritative backend; when blocking format/missing errors exist,
 * also surfaces any detectable range/RPM errors alongside them.
 */
export function validateAndBuildVehiclePayload(form, curveText = '', reference = null) {
  const data = structuredClone(form);
  const blockingErrors = {};
  const domainErrors = {};
  const parsedNumbers = {};

  function record(target, path, msg) {
    target[path] = target[path] ? `${target[path]} ${msg}` : msg;
  }

  for (const group of FIELD_GROUPS) {
    for (const field of group.fields) {
      const path = group.section + '.' + field.key;
      const raw = form[group.section]?.[field.key];
      if (field.type === 'number' || field.key === 'num_gears') {
        const parsed = parseFiniteInput(raw);
        if (!parsed.ok) {
          record(blockingErrors, path, parsed.reason);
        } else {
          data[group.section][field.key] = parsed.value;
          parsedNumbers[path] = parsed.value;
          const boundMsg = checkNumberBounds(path, parsed.value, BACKEND_NUMBER_RULES[path]);
          if (boundMsg) record(domainErrors, path, boundMsg);
        }
      } else {
        const text = String(raw ?? '').trim();
        data[group.section][field.key] = text;
        if (!text) record(blockingErrors, path, 'Is required.');
      }
    }
  }

  const crrPath = 'resistance.' + RESISTANCE_FIELD.key;
  const parsedCrr = parseFiniteInput(form.resistance?.rolling_resistance_coeff);
  if (!parsedCrr.ok) {
    record(blockingErrors, crrPath, parsedCrr.reason);
  } else {
    data.resistance.rolling_resistance_coeff = parsedCrr.value;
    const boundMsg = checkNumberBounds(crrPath, parsedCrr.value, BACKEND_NUMBER_RULES[crrPath]);
    if (boundMsg) record(domainErrors, crrPath, boundMsg);
  }

  data.transmission.gear_ratios = (form.transmission?.gear_ratios || []).map((value, index) => {
    const path = 'transmission.gear_ratios.' + index;
    const parsed = parseFiniteInput(value);
    if (!parsed.ok) {
      record(blockingErrors, path, parsed.reason);
      return value;
    }
    if (parsed.value < 0.05 || parsed.value > 20) {
      record(domainErrors, path, 'Must be a finite number between 0.05 and 20.');
    }
    return parsed.value;
  });

  const idle = parsedNumbers['engine.idle_rpm'];
  const torqueRpm = parsedNumbers['engine.peak_torque_rpm'];
  const powerRpm = parsedNumbers['engine.power_rpm'];
  const redline = parsedNumbers['engine.redline_rpm'];
  if (idle !== undefined && torqueRpm !== undefined && torqueRpm <= idle) {
    record(domainErrors, 'engine.peak_torque_rpm', `Must be greater than Idle RPM (${idle}).`);
  }
  if (torqueRpm !== undefined && powerRpm !== undefined && powerRpm <= torqueRpm) {
    record(domainErrors, 'engine.power_rpm', `Must be greater than Peak Torque RPM (${torqueRpm}).`);
  }
  if (powerRpm !== undefined && redline !== undefined && redline <= powerRpm) {
    record(domainErrors, 'engine.redline_rpm', `Must be greater than Rated Power RPM (${powerRpm}).`);
  }
  if (idle !== undefined && redline !== undefined && redline - idle <= 200) {
    record(domainErrors, 'engine.redline_rpm', `Must exceed Idle RPM (${idle}) by more than 200 RPM for the shift model.`);
  }

  const computedRadius = wheelRadius(data.wheels);
  if (computedRadius !== null) {
    data.wheels.wheel_radius_m = computedRadius;
  } else {
    delete data.wheels.wheel_radius_m;
  }
  delete data.engine.torque_curve_points;
  if (curveText.trim()) {
    try {
      data.engine.torque_curve_points = JSON.parse(curveText);
    } catch {
      record(blockingErrors, 'engine.torque_curve_points', 'Measured torque curve must be valid JSON.');
    }
  }

  if (Object.keys(blockingErrors).length > 0) {
    const combined = { ...domainErrors };
    for (const [path, msg] of Object.entries(blockingErrors)) {
      combined[path] = msg;
    }
    return { valid: false, payload: null, fieldErrors: combined };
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
  return { valid: true, payload: data, fieldErrors: {} };
}

export function validateAndBuildTuning(tuning) {
  const values = {};
  const blockingErrors = {};
  const domainErrors = {};
  for (const [key, spec] of Object.entries(TUNING_SPECS)) {
    const path = 'tuning.' + key;
    const parsed = parseFiniteInput(tuning[key]);
    if (!parsed.ok) {
      blockingErrors[path] = parsed.reason;
    } else {
      values[key] = parsed.value;
      if (spec.integer && !Number.isInteger(parsed.value)) {
        domainErrors[path] = 'Must be a whole number.';
      } else if (parsed.value < spec.min || parsed.value > spec.max) {
        domainErrors[path] = `Must be between ${spec.min} and ${spec.max}.`;
      }
    }
  }
  if (Object.keys(blockingErrors).length > 0) {
    return { valid: false, tuning: null, fieldErrors: { ...domainErrors, ...blockingErrors } };
  }
  return { valid: true, tuning: values, fieldErrors: {} };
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
