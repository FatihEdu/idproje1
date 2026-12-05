// Requires Node 22+ (native WebSocket) and a disposable backend.
import assert from "node:assert/strict";
import { Api } from "../src/api.js";
import { Session } from "../src/session.js";
const base = process.argv[2];
if (!base) throw Error("Test backend URL required");
const api = new Api(base);
let state;
const session = new Session(api, (s) => (state = s), { pollMs: 1000 });
async function wait(fn, ms = 12000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    if (fn()) return;
    await new Promise((r) => setTimeout(r, 50));
  }
  throw Error("Timed out: " + JSON.stringify(state));
}
async function post(path, data) {
  const r = await fetch(base + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  assert.equal(r.status, 201, await r.text());
}
function sample(id, valid = true) {
  return {
    schema_version: 1,
    sample_id: id,
    observed_at_host_utc: new Date().toISOString(),
    fm: {
      valid,
      frequency_khz: valid ? 103000 : null,
      snr_raw: valid ? 23 : null,
      rssi_raw: valid ? -78 : null,
      snr_quality: valid ? "good" : null,
      status_age_ms: 100,
      rds_state: valid ? "RECEIVING" : null,
      rds: { ps: valid ? "TEST FM" : null, rt: null, pi: null, ecc: null },
    },
    gps: {
      position_valid: false,
      latitude: null,
      longitude: null,
      accuracy_m: null,
      fix_age_ms: null,
      time_estimated_utc: null,
      time_quality: null,
      time_estimate_usable: false,
      time_source: null,
      time_anchor_origin: null,
      time_is_authoritative_utc: false,
      time_accuracy_bound_ms: null,
      time_last_verified_sync_age_ms: null,
    },
    errors: valid ? {} : { fm: "timeout" },
  };
}
try {
  session.start();
  await wait(
    () => state.connection === "open" && state.rest === "ok" && state.lastPong,
  );
  assert.equal(state.summary.telemetry.sample, null);
  console.log("PASS initial empty snapshot, REST, WS and pong");
  await post("/api/telemetry/radio", sample("integration-a"));
  await wait(
    () => state.summary.telemetry.sample?.sample_id === "integration-a",
  );
  assert.equal(state.history.at(-1).snr_raw, 23);
  console.log("PASS live radio and normalized history");
  await post("/api/telemetry/radio", sample("integration-b", false));
  await wait(
    () => state.summary.telemetry.sample?.sample_id === "integration-b",
  );
  assert.equal(state.history.at(-1).snr_raw, null);
  assert.equal(state.summary.telemetry.sample.errors.fm, "timeout");
  console.log("PASS invalid FM and errors");
  await post("/api/telemetri", {
    schema_version: "1.0",
    kaynak_kesit_id: "integration-weather",
    zaman: new Date().toISOString(),
    hava_durumu_anonsu_mu: true,
    genel_ozet: null,
    inceleme_bayragi: false,
    kaynak_istasyon: "TEST FM",
    ham_transkript: "İstanbul bulutlu.",
    tahminler: [
      {
        sehir: "İstanbul",
        sicaklik: 9,
        en_dusuk_sicaklik: 6,
        en_yuksek_sicaklik: 12,
        durum: "Bulutlu",
        inceleme_bayragi: false,
      },
    ],
  });
  await wait(
    () =>
      state.summary.latest_bulletin?.kaynak_kesit_id === "integration-weather",
  );
  assert.equal((await api.city("İstanbul")).latest.sicaklik, 9);
  console.log("PASS bulletin refresh and Turkish city query");
  const old = session.socket;
  old.close();
  await wait(() => session.socket !== old && state.connection === "open");
  await wait(() => state.lastPong);
  assert.equal(
    state.summary.latest_bulletin.kaynak_kesit_id,
    "integration-weather",
  );
  console.log("PASS socket close / reconnect / snapshot");
  await wait(() => state.summary.telemetry.stale === true, 18000);
  console.log("PASS stale telemetry via periodic REST refresh");
  assert.equal((await api.history()).count, 2);
  assert.equal((await api.cities()).count, 1);
  assert.equal((await api.latestWeather()).available, true);
  assert.equal((await api.latestTelemetry()).available, true);
  assert.equal(
    (await api.bulletin("integration-weather")).kaynak_kesit_id,
    "integration-weather",
  );
  await api.bulletins();
  await api.health();
  console.log("PASS all read endpoints");
} finally {
  session.stop();
}
