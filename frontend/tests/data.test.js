import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import {
  requiredNumber, wheelRadius, resizedRatios, formFromVehicle,
  buildVehiclePayload, metricChange, numericTuning, formatted,
  validateAndBuildVehiclePayload, validateAndBuildTuning, fieldErrorSummary,
} from '../src/data.js';

const sample = JSON.parse(await readFile(new URL('../../data/sample_vehicle.json', import.meta.url), 'utf8'));

test('zero driver mass is preserved in a complete JSON payload', () => {
  const form = formFromVehicle(sample);
  form.vehicle.driver_mass_kg = '0';
  const result = buildVehiclePayload(form, '', sample);
  assert.equal(result.vehicle.driver_mass_kg, 0);
  assert.equal(sample.vehicle.driver_mass_kg, 75);
  assert.match(result.provenance_and_scientific_notes['vehicle.driver_mass_kg'], /User-provided/);
});

test('blank, boolean and non-finite inputs are rejected instead of defaulted', () => {
  for (const value of ['', ' ', null, undefined, true, 'NaN', Infinity]) {
    assert.throws(() => requiredNumber(value, 'Mass'));
  }
  const form = formFromVehicle(sample);
  form.vehicle.mass_kg = '';
  assert.throws(() => buildVehiclePayload(form), /Curb mass/);
});

test('wheel radius updates with tyre dimensions', () => {
  assert.equal(wheelRadius(sample.wheels), 0.2684);
  assert.equal(wheelRadius({ ...sample.wheels, rim_diameter_in: '13' }), 0.2811);
  assert.equal(wheelRadius({ ...sample.wheels, tyre_width_mm: '' }), null);
});

test('gear resizing preserves entered ratios without inventing new specifications', () => {
  assert.deepEqual(resizedRatios(['3.5', '2.1', '1.3', '0.9'], 6), ['3.5', '2.1', '1.3', '0.9', '', '']);
  assert.deepEqual(resizedRatios(['3.5', '2.1', '1.3'], 2), ['3.5', '2.1']);
});

test('payload recalculates wheel radius and parses optional measured curves', () => {
  const form = formFromVehicle(sample);
  form.wheels.rim_diameter_in = '13';
  const result = buildVehiclePayload(form, '[[850,42],[3000,62],[5000,52]]', sample);
  assert.equal(result.wheels.wheel_radius_m, 0.2811);
  assert.equal(result.engine.torque_curve_points.length, 3);
  assert.throws(() => buildVehiclePayload(form, '['), /valid JSON/);
});

test('metric improvements use the correct direction and handle undefined values', () => {
  assert.equal(metricChange(10, 9, true).improvement, 10);
  assert.equal(metricChange(20, 22).improvement, 10);
  assert.equal(metricChange(20, 19).good, false);
  assert.equal(metricChange(null, 1), null);
  assert.equal(formatted(null), 'N/A');
  assert.deepEqual(numericTuning({ ignition_timing_deg: '0' }), { ignition_timing_deg: 0 });
});

test('multi-field form validation collects missing, invalid JSON, and domain errors together', () => {
  const form = formFromVehicle(sample);
  form.vehicle.mass_kg = '';
  form.engine.redline_rpm = '4000';
  form.transmission.gear_ratios[0] = '-1';
  const result = validateAndBuildVehiclePayload(form, '[', sample);
  assert.equal(result.valid, false);
  assert.ok(result.fieldErrors['vehicle.mass_kg']);
  assert.ok(result.fieldErrors['engine.redline_rpm']);
  assert.ok(result.fieldErrors['transmission.gear_ratios.0']);
  assert.ok(result.fieldErrors['engine.torque_curve_points']);
  const summary = fieldErrorSummary(result.fieldErrors);
  assert.ok(summary.some(line => line.includes('Curb mass (kg)')));
  assert.ok(summary.some(line => line.includes('Redline RPM')));
});

test('tuning validation collects all invalid tuning fields together', () => {
  const result = validateAndBuildTuning({
    ignition_timing_deg: '',
    fuel_trim_pct: '-50',
    final_drive_multiplier: '1',
    shift_rpm_delta: '1.5',
    tyre_pressure_psi: '30',
  });
  assert.equal(result.valid, false);
  assert.ok(result.fieldErrors['tuning.ignition_timing_deg']);
  assert.ok(result.fieldErrors['tuning.fuel_trim_pct']);
  assert.ok(result.fieldErrors['tuning.shift_rpm_delta']);
});
