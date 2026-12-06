/** Real-browser checks with isolated Flask/Vite test ports. No Git operations. */
import { before, after, test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import net from 'node:net';
import { chromium } from 'playwright';

const frontend = fileURLToPath(new URL('../', import.meta.url));
const root = path.resolve(frontend, '..');
const artifacts = path.join(frontend, 'test-artifacts');
const backendURL = 'http://127.0.0.1:5501';
const frontendURL = 'http://127.0.0.1:5175';
const children = [];
let browser;
let logs = '';

async function freePort(port) {
  await new Promise((resolve, reject) => {
    const server = net.createServer();
    server.once('error', () => reject(new Error('Test port ' + port + ' is occupied. Stop that service or change the test ports.')));
    server.listen(port, '127.0.0.1', () => server.close(resolve));
  });
}
function start(command, args, cwd, env = {}) {
  const child = spawn(command, args, { cwd, windowsHide: true, env: { ...process.env, ...env }, stdio: 'pipe' });
  child.on('error', error => { logs += error.message; });
  child.stdout.on('data', data => { logs = (logs + data).slice(-12000); });
  child.stderr.on('data', data => { logs = (logs + data).slice(-12000); });
  children.push(child);
}
async function waitFor(url) {
  const deadline = Date.now() + 30000;
  while (Date.now() < deadline) {
    try { if ((await fetch(url)).ok) return; } catch {}
    await new Promise(resolve => setTimeout(resolve, 150));
  }
  throw new Error('Server did not start: ' + url + '\n' + logs);
}
async function ready(page, url = frontendURL) {
  await page.goto(url);
  await page.waitForFunction(() => document.querySelector('#vehicle-model')?.value === 'Omni');
  await page.getByRole('button', { name: 'Validate inputs', exact: true }).waitFor();
}
async function action(page, name, endpoint) {
  const pending = page.waitForResponse(response => response.url().includes(endpoint)
    && response.request().method() === 'POST', { timeout: 90000 });
  await page.getByRole('button', { name, exact: true }).click();
  const response = await pending;
  assert.equal(response.status(), 200);
  const result = await response.json();
  await page.waitForFunction(() => !document.querySelector('.processing'));
  return result;
}
async function checkWidth(page) {
  const layout = await page.evaluate(() => ({ width: innerWidth, scroll: document.documentElement.scrollWidth,
    overflow: Array.from(document.querySelectorAll('*')).filter(element =>
      element.getBoundingClientRect().right > innerWidth + 1 && !element.closest('.table-scroll'))
      .slice(0, 12).map(element => ({ tag: element.tagName, class: element.className,
        right: element.getBoundingClientRect().right, text: element.textContent.slice(0, 50) })) }));
  assert.equal(layout.scroll <= layout.width + 1, true, JSON.stringify(layout));
}

before(async () => {
  await freePort(5501);
  await freePort(5175);
  const python = process.env.PYTHON_EXECUTABLE || path.join(root, '.venv',
    process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
  start(python, ['-B', '-m', 'flask', '--app', 'backend.app:create_app', 'run',
    '--host', '127.0.0.1', '--port', '5501', '--no-reload'], root);
  start(process.execPath, [path.join(frontend, 'node_modules/vite/bin/vite.js'),
    '--host', '127.0.0.1', '--port', '5175', '--strictPort'], frontend,
    { API_PROXY_TARGET: backendURL });
  await Promise.all([waitFor(backendURL + '/api/health'), waitFor(frontendURL)]);
  const executablePath = [
    process.env.BROWSER_EXECUTABLE,
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
  ].find(candidate => candidate && existsSync(candidate));
  browser = await chromium.launch({ headless: true, ...(executablePath ? { executablePath } : {}) });
  mkdirSync(artifacts, { recursive: true });
}, { timeout: 60000 });

after(async () => {
  await browser?.close();
  for (const child of children) if (child.exitCode === null) child.kill();
});

test('desktop workflow: validation, dynamic inputs, stock/tuned runs and both search stages', { timeout: 180000 }, async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  try {
    await ready(page);
    await checkWidth(page);
    const sampleSelect = page.locator('#sample-vehicle-select');
    assert.deepEqual(
      await sampleSelect.locator('option').allTextContents(),
      ['Maruti Suzuki Omni', 'Hyundai i20', 'Honda City', 'Custom'],
    );
    await sampleSelect.selectOption('hyundai_i20');
    assert.equal(await page.locator('#vehicle-model').inputValue(), 'i20');
    await sampleSelect.selectOption('honda_city');
    assert.equal(await page.locator('#vehicle-model').inputValue(), 'City');
    await sampleSelect.selectOption('custom');
    assert.equal(await page.locator('#vehicle-manufacturer').inputValue(), '');
    assert.equal(await page.locator('#vehicle-model').inputValue(), '');
    assert.equal(await page.locator('#vehicle-mass_kg').inputValue(), '');
    await sampleSelect.selectOption('maruti_suzuki_omni');
    assert.equal(await page.locator('#vehicle-model').inputValue(), 'Omni');
    await page.locator('#vehicle-driver_mass_kg').fill('0');
    const checked = await action(page, 'Validate inputs', '/api/validate');
    assert.equal(checked.data.vehicle.driver_mass_kg, 0);
    await page.locator('#vehicle-driver_mass_kg').fill('75');
    await page.locator('#transmission-num_gears').selectOption('6');
    assert.equal(await page.locator('.gear-grid input').count(), 6);
    await page.locator('#gear-5').fill('0.78');
    await page.locator('#gear-6').fill('0.65');
    await page.locator('#transmission-num_gears').selectOption('4');
    assert.equal(await page.locator('.gear-grid input').count(), 4);
    await page.locator('#wheels-rim_diameter_in').fill('13');
    assert.equal(await page.locator('#wheel-radius').textContent(), '0.2811');
    await page.locator('#wheels-rim_diameter_in').fill('12');

    const stock = await action(page, 'Simulate stock baseline', '/api/simulate');
    assert.equal(stock.stock.metrics.time_0_100_sec, 36.06);
    assert.deepEqual(stock.stock.fuel_breakdown, stock.recommended.fuel_breakdown);
    await page.locator('#tuning-ignition_timing_deg').fill('3');
    await page.locator('#tuning-fuel_trim_pct').fill('5');
    const tuned = await action(page, 'Simulate tuning', '/api/simulate');
    assert.ok(tuned.recommended.metrics.power_ps > tuned.stock.metrics.power_ps);

    await page.locator('#vehicle-mass_kg').fill('-1');
    const invalidPending = page.waitForResponse(response => response.url().includes('/api/validate'));
    await page.getByRole('button', { name: 'Validate inputs', exact: true }).click();
    assert.equal((await invalidPending).status(), 400);
    await page.locator('.notice-danger').waitFor();
    await page.locator('#vehicle-mass_kg-error').waitFor();
    await page.locator('#vehicle-mass_kg').fill('800');
    assert.equal(await page.locator('#vehicle-mass_kg-error').count(), 0);

    const performance = await action(page, 'Run grid search optimization', '/api/optimize');
    assert.equal(performance.evaluated_count, 324);
    assert.equal(await page.locator('.ranked-table tbody tr').count(), 5);
    await page.waitForFunction(() => document.querySelectorAll('canvas').length === 6);
    assert.equal(await page.evaluate(() => Array.from(document.querySelectorAll('canvas')).every(canvas =>
      canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data.some(value => value !== 0))), true);
    await page.locator('#results').scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(artifacts, 'desktop-results.png') });

    await page.locator('input[name="objective"][value="balanced"]').check();
    await page.locator('#performance-weight').focus();
    await page.locator('#performance-weight').press('ArrowRight');
    await page.locator('#performance-weight').press('ArrowRight');
    await page.locator('input[name="stage"][value="2"]').check();
    assert.equal(await page.locator('.radio-card.selected').count(), 2);
    const balanced = await action(page, 'Run grid search optimization', '/api/optimize');
    assert.equal(balanced.evaluated_count, 1200);
    assert.equal(balanced.weights.performance, 0.8);
    assert.ok(balanced.pareto_front.length);
    await checkWidth(page);
    await page.locator('#charts').scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(artifacts, 'desktop-charts.png') });
    assert.deepEqual(errors, []);
  } finally { await page.close(); }
});

test('mobile and tablet layouts, efficiency search and recoverable API failures', { timeout: 120000 }, async () => {
  const page = await browser.newPage({ viewport: { width: 375, height: 812 }, reducedMotion: 'reduce' });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  try {
    await ready(page);
    await checkWidth(page);
    const sampleSelect = page.locator('#sample-vehicle-select');
    assert.deepEqual(
      await sampleSelect.locator('option').allTextContents(),
      ['Maruti Suzuki Omni', 'Hyundai i20', 'Honda City', 'Custom'],
    );
    await sampleSelect.selectOption('hyundai_i20');
    assert.equal(await page.locator('#vehicle-model').inputValue(), 'i20');
    await sampleSelect.selectOption('honda_city');
    assert.equal(await page.locator('#vehicle-model').inputValue(), 'City');
    await sampleSelect.selectOption('custom');
    assert.equal(await page.locator('#vehicle-manufacturer').inputValue(), '');
    assert.equal(await page.locator('#vehicle-model').inputValue(), '');
    assert.equal(await page.locator('#vehicle-mass_kg').inputValue(), '');
    await sampleSelect.selectOption('maruti_suzuki_omni');
    assert.equal(await page.locator('#vehicle-model').inputValue(), 'Omni');
    await page.locator('input[name="objective"][value="efficiency"]').check();
    const result = await action(page, 'Run grid search optimization', '/api/optimize');
    assert.ok(result.recommended.metrics.combined_km_per_liter > result.stock.metrics.combined_km_per_liter);
    await checkWidth(page);
    await page.locator('#results').scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(artifacts, 'mobile-results.png') });
    await page.locator('#charts').scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(artifacts, 'mobile-charts.png') });
    for (const width of [320, 768, 1024]) {
      await page.setViewportSize({ width, height: 900 });
      await checkWidth(page);
    }
    await page.route('**/api/simulate', route => route.fulfill({
      status: 500, contentType: 'application/json', body: JSON.stringify({ message: 'Synthetic API failure for browser verification.' }),
    }));
    await page.getByRole('button', { name: 'Simulate tuning', exact: true }).click();
    await page.getByText('Synthetic API failure for browser verification.', { exact: true }).waitFor();
    await page.waitForFunction(() => !document.querySelector('.processing'));
    assert.equal(await page.getByRole('button', { name: 'Simulate tuning', exact: true }).isEnabled(), true);
    await page.unroute('**/api/simulate');
    await action(page, 'Simulate stock baseline', '/api/simulate');
    assert.deepEqual(errors, []);
  } finally { await page.close(); }
});

test('built dashboard is served by Flask and can call its own APIs', { timeout: 60000 }, async () => {
  const response = await fetch(backendURL);
  assert.equal(response.status, 200);
  assert.match(await response.text(), /assets\/index-/);
  const page = await browser.newPage({ reducedMotion: 'reduce' });
  try {
    await ready(page, backendURL);
    const result = await action(page, 'Simulate stock baseline', '/api/simulate');
    assert.equal(result.stock.metrics.combined_km_per_liter, 18.62);
    assert.equal(await page.locator('canvas').count(), 6);
  } finally { await page.close(); }
});
