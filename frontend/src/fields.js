const number = (key, label, min, max, step = 1, source = 'ref', hint = '') =>
  ({ key, label, min, max, step, source, hint, type: 'number' });
const select = (key, label, options, source = 'ref', hint = '') =>
  ({ key, label, options, source, hint, type: 'select' });

export const FIELD_GROUPS = [
  { section: 'vehicle', title: 'General vehicle data', fields: [
    { key: 'manufacturer', label: 'Manufacturer', type: 'text', source: 'ref' },
    { key: 'model', label: 'Model', type: 'text', source: 'ref' },
    number('year', 'Year', 1886, 2100),
    number('mass_kg', 'Curb mass (kg)', 1, 10000, 1, 'ref', 'Unladen vehicle mass'),
    number('driver_mass_kg', 'Driver / payload (kg)', 0, 1000, 1, 'assumed', 'Zero is allowed'),
  ] },
  { section: 'engine', title: 'Engine and powertrain', fields: [
    number('displacement_cc', 'Displacement (cc)', 1, 12000),
    number('cylinders', 'Cylinders', 1, 16),
    select('fuel_type', 'Fuel type', [['petrol', 'Petrol'], ['diesel', 'Diesel']]),
    select('aspiration', 'Aspiration', [['naturally_aspirated', 'Naturally aspirated'], ['turbocharged', 'Turbocharged']],
      'ref', 'Rated output represents aspiration; turbo lag is not modelled'),
    number('stock_power_ps', 'Rated power (PS)', 0.1, 2000, 0.1, 'ref', 'PS means metric horsepower'),
    number('power_rpm', 'Rated power RPM', 401, 18000),
    number('peak_torque_nm', 'Peak torque (Nm)', 0.1, 3000, 0.1),
    number('peak_torque_rpm', 'Peak torque RPM', 401, 18000),
    number('idle_rpm', 'Idle RPM', 401, 18000, 1, 'assumed'),
    number('redline_rpm', 'Redline RPM', 401, 18000),
  ] },
  { section: 'transmission', title: 'Transmission and drivetrain', fields: [
    select('type', 'Transmission type', [['manual', 'Manual'], ['automatic', 'Automatic']],
      'ref', 'Both use the educational fixed 0.25 s shift-delay model'),
    select('drivetrain', 'Drivetrain layout', [['RWD', 'Rear-wheel drive'], ['FWD', 'Front-wheel drive'], ['AWD', 'All-wheel drive']]),
    number('drivetrain_efficiency', 'Drivetrain efficiency', 0.41, 0.98, 0.01, 'assumed'),
    number('final_drive', 'Final-drive ratio', 0.1, 20, 0.001),
    select('num_gears', 'Number of gears', Array.from({ length: 10 }, (_, i) => [String(i + 1), String(i + 1)])),
  ] },
  { section: 'wheels', title: 'Wheels and tyre kinematics', fields: [
    number('tyre_width_mm', 'Tyre width (mm)', 51, 450),
    number('aspect_ratio', 'Aspect ratio (%)', 21, 120),
    number('rim_diameter_in', 'Rim diameter (in)', 9, 30, 0.5),
    number('tyre_pressure_psi', 'Stock tyre pressure (psi)', 1, 100, 0.5, 'assumed'),
  ] },
  { section: 'aerodynamics', title: 'Aerodynamics and road resistance', fields: [
    number('drag_coefficient', 'Drag coefficient (Cd)', 0.11, 1.5, 0.01, 'model'),
    number('frontal_area_m2', 'Frontal area (m²)', 0.51, 8, 0.01, 'model'),
  ] },
];

export const RESISTANCE_FIELD = number('rolling_resistance_coeff',
  'Rolling resistance coefficient (Crr)', 0.003, 0.1, 0.001, 'assumed');
