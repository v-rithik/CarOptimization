import test from 'node:test';
import assert from 'node:assert/strict';
import { apiRequest, ApiError } from '../src/api.js';

test('API sends JSON POST bodies and parses successful results', async () => {
  const original = globalThis.fetch;
  globalThis.fetch = async (url, options) => {
    assert.equal(url, '/api/validate');
    assert.equal(options.method, 'POST');
    assert.equal(options.headers['Content-Type'], 'application/json');
    assert.deepEqual(JSON.parse(options.body), { mass: 0 });
    return { ok: true, json: async () => ({ valid: true }) };
  };
  try { assert.deepEqual(await apiRequest('/api/validate', { mass: 0 }), { valid: true }); }
  finally { globalThis.fetch = original; }
});

test('API validation failures retain HTTP status and field errors', async () => {
  const original = globalThis.fetch;
  globalThis.fetch = async () => ({
    ok: false,
    status: 400,
    json: async () => ({
      errors: ['mass must be positive'],
      field_errors: { 'vehicle.mass_kg': 'Must be greater than 0.' },
    }),
  });
  try {
    await assert.rejects(apiRequest('/api/validate', {}), error =>
      error instanceof ApiError
      && error.status === 400
      && error.errors[0].includes('mass')
      && error.fieldErrors['vehicle.mass_kg'] === 'Must be greater than 0.');
  } finally { globalThis.fetch = original; }
});

test('network errors and non-JSON responses produce usable messages', async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async () => { throw new TypeError('network'); };
    await assert.rejects(apiRequest('/api/health'), /Unable to reach/);
    globalThis.fetch = async () => ({ status: 500, json: async () => { throw new SyntaxError(); } });
    await assert.rejects(apiRequest('/api/health'), /unreadable response/);
  } finally { globalThis.fetch = original; }
});
