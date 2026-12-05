const object = (x) => x !== null && typeof x === "object" && !Array.isArray(x);
const number = (x) => (typeof x === "number" && Number.isFinite(x) ? x : null);
export function normalizePoint(row) {
  if (!object(row) || typeof row.sample_id !== "string") return null;
  const fm = object(row.fm) ? row.fm : row;
  const valid = object(row.fm) ? fm.valid === true : row.fm_valid === true;
  return {
    id: row.id,
    sample_id: row.sample_id,
    received_at_utc: row.received_at_utc ?? null,
    observed_at_host_utc: row.observed_at_host_utc ?? null,
    fm_valid: valid,
    snr_raw: valid ? number(fm.snr_raw) : null,
    rssi_raw: valid ? number(fm.rssi_raw) : null,
    frequency_khz: valid ? number(fm.frequency_khz) : null,
    snr_quality: valid ? (fm.snr_quality ?? null) : null,
  };
}
export function mergeHistory(...lists) {
  const map = new Map();
  for (const row of lists.flat()) {
    const p = normalizePoint(row);
    if (p) map.set(p.sample_id, p);
  }
  return [...map.values()]
    .sort((a, b) => (a.id ?? 0) - (b.id ?? 0))
    .slice(-120);
}
export function validateSummary(s) {
  if (
    !object(s) ||
    !Array.isArray(s.cities) ||
    !Array.isArray(s.snr_history) ||
    !object(s.telemetry) ||
    !object(s.health) ||
    !("latest_bulletin" in s)
  )
    throw new Error("Beklenmeyen dashboard veri biçimi.");
  return s;
}
export function initialState() {
  return {
    summary: null,
    history: [],
    connection: "idle",
    rest: "idle",
    lastSync: null,
    lastEvent: null,
    lastPong: null,
    error: null,
    protocolError: null,
    receivedEvents: 0,
  };
}
export function applySummary(state, s, { preserveLive = false } = {}) {
  validateSummary(s);
  const old = state.summary?.telemetry?.sample;
  const incoming = s.telemetry.sample;
  const keep = preserveLive && old && (!incoming || old.id > incoming.id);
  const summary = keep ? { ...s, telemetry: state.summary.telemetry } : s;
  return {
    ...state,
    summary,
    history: mergeHistory(
      s.snr_history,
      keep ? state.history : [],
      summary.telemetry.sample ? [summary.telemetry.sample] : [],
    ),
    rest: "ok",
    lastSync: Date.now(),
    error: null,
  };
}
export function applyRadio(state, record) {
  if (!normalizePoint(record) || !object(record.fm) || !object(record.gps))
    throw new Error("Geçersiz canlı telemetri.");
  if (!state.summary) return state;
  const previous = state.summary.telemetry.sample;
  const newer = !previous || record.id >= previous.id;
  return {
    ...state,
    summary: newer
      ? {
          ...state.summary,
          telemetry: {
            available: true,
            status: record.status,
            stale: record.stale,
            age_seconds: record.age_seconds,
            sample: record,
          },
        }
      : state.summary,
    history: mergeHistory(state.history, [record]),
  };
}
export function formatValue(value) {
  return value == null
    ? "—"
    : typeof value === "boolean"
      ? value
        ? "Evet"
        : "Hayır"
      : typeof value === "object"
        ? JSON.stringify(value)
        : String(value);
}
