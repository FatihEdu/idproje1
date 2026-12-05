import test from "node:test";
import assert from "node:assert/strict";
import { Api, backendOrigin } from "../src/api.js";
import {
  normalizePoint,
  mergeHistory,
  applySummary,
  applyRadio,
  initialState,
  formatValue,
} from "../src/store.js";
const flat = {
  id: 1,
  sample_id: "a",
  fm_valid: true,
  snr_raw: 0,
  rssi_raw: -78,
  frequency_khz: 103000,
};
const live = {
  id: 2,
  sample_id: "b",
  fm: { valid: true, snr_raw: 23, rssi_raw: null, frequency_khz: 103000 },
  gps: { position_valid: false },
  status: "live",
  stale: false,
  age_seconds: 0,
};
const summary = {
  cities: [],
  latest_bulletin: null,
  telemetry: { sample: null },
  snr_history: [],
  health: {},
};
test("flat and nested shapes; true zero and null preserved", () => {
  assert.equal(normalizePoint(flat).snr_raw, 0);
  assert.equal(normalizePoint(live).rssi_raw, null);
  assert.equal(normalizePoint(live).snr_raw, 23);
});
test("invalid FM measurements become null, not zero", () => {
  assert.equal(normalizePoint({ ...flat, fm_valid: false }).snr_raw, null);
  assert.equal(formatValue(null), "—");
  assert.equal(formatValue(0), "0");
});
test("history deduplicates and sorts", () => {
  assert.deepEqual(
    mergeHistory([live, flat, live]).map((p) => p.id),
    [1, 2],
  );
});
test("history bounded to 120", () => {
  assert.equal(
    mergeHistory(
      Array.from({ length: 140 }, (_, i) => ({
        ...flat,
        id: i,
        sample_id: String(i),
      })),
    ).length,
    120,
  );
});
test("empty snapshot and radio update", () => {
  let s = applySummary(initialState(), summary);
  s = applyRadio(s, live);
  assert.equal(s.summary.telemetry.sample.id, 2);
  assert.equal(s.history.length, 1);
});
test("older REST response cannot overwrite newer live reading", () => {
  let s = applyRadio(applySummary(initialState(), summary), live);
  s = applySummary(s, summary, { preserveLive: true });
  assert.equal(s.summary.telemetry.sample.id, 2);
});
test("invalid summary rejected", () => {
  assert.throws(() => applySummary(initialState(), {}));
});
test("URL validation and encoding", () => {
  assert.throws(() => backendOrigin("ftp://localhost"));
  assert.throws(() => backendOrigin("http://localhost/path"));
  assert.equal(
    new Api("https://example.org").wsUrl(),
    "wss://example.org/ws/dashboard",
  );
});
test("read endpoint without authentication", async () => {
  const api = new Api("http://localhost:5000", async (url, options) => {
    assert.equal(url.pathname, "/api/weather/cities/%C4%B0stanbul");
    assert.equal(options.headers, undefined);
    return { ok: true, json: async () => ({ ok: true }) };
  });
  assert.deepEqual(await api.city("İstanbul"), { ok: true });
});
test("HTTP error exposes status", async () => {
  const api = new Api("http://localhost:5000", async () => ({
    ok: false,
    status: 404,
  }));
  await assert.rejects(api.city("Ankara"), { status: 404 });
});

import { defaultBackendOrigin } from "../src/config.js";
test("fetch receiver is globalThis, not Api instance (browser regression)", async () => {
  const api = new Api("http://localhost:5000", function () {
    assert.equal(this, globalThis);
    return Promise.resolve({ ok: true, json: async () => ({ ok: true }) });
  });
  assert.deepEqual(await api.health(), { ok: true });
});
test("automatic backend address: local and Pi network", () => {
  assert.equal(
    defaultBackendOrigin({ hostname: "127.0.0.1", protocol: "http:" }),
    "http://127.0.0.1:5000",
  );
  assert.equal(
    defaultBackendOrigin({ hostname: "192.168.1.42", protocol: "http:" }),
    "http://192.168.1.42:5000",
  );
});
