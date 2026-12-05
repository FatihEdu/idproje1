export const key = (s) =>
  String(s ?? "")
    .trim()
    .replace(/[İIı]/g, "i")
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/\s+/g, " ");
export const finite = (n) => typeof n === "number" && Number.isFinite(n);
export function weatherIcon(s) {
  const k = key(s);
  if (/karla karisik/.test(k)) return "sleet";
  if (/kar yagis|karli/.test(k)) return "snow";
  if (/firtina/.test(k)) return "storm";
  if (/saganak|yagmur|yagis/.test(k)) return "rain";
  if (/parcali|az bulut/.test(k)) return "partly";
  if (/bulut/.test(k)) return "cloud";
  if (/sis|pus/.test(k)) return "fog";
  if (/ruzgar/.test(k)) return "wind";
  if (/gunesli|^acik$/.test(k)) return "sun";
  return "unknown";
}
export const weatherSymbols = {
  sun: "☀",
  partly: "⛅",
  cloud: "☁",
  rain: "☔",
  snow: "❄",
  sleet: "🌨",
  storm: "⚡",
  fog: "≋",
  wind: "↝",
  unknown: "?",
};
export const temperature = (n) =>
  finite(n) ? `${n.toLocaleString("tr-TR")} °C` : "—";
export function stamp(v) {
  if (!v) return "—";
  if (typeof v === "string" && !/(Z|[+-]\d\d:\d\d)$/i.test(v))
    return `${v} (saat dilimi belirtilmemiş)`;
  const d = new Date(v);
  return Number.isFinite(d.getTime())
    ? d.toLocaleString("tr-TR", { timeZone: "Europe/Istanbul" })
    : "—";
}
export function citiesWithData(names, rows) {
  const by = new Map((rows ?? []).map((r) => [key(r.sehir), r]));
  return names
    .map((name) => ({ name, record: by.get(key(name)) ?? null }))
    .sort((a, b) => a.name.localeCompare(b.name, "tr"));
}
export function recordStatus(r, online = true) {
  return !r
    ? "Veri yok"
    : !online
      ? "Bağlantı yok / son kayıt"
      : r.stale
        ? r.inceleme_bayragi
          ? "Eski kayıt / inceleme gerekli"
          : "Eski kayıt"
        : r.inceleme_bayragi
          ? "İnceleme gerekli"
          : "Güncel";
}
export function chartSeries(rows, metric) {
  return rows
    .map((r) => ({
      t: Date.parse(r.received_at_utc),
      v: r.fm_valid === true && finite(r[metric]) ? r[metric] : null,
      frequency: r.frequency_khz ?? null,
    }))
    .filter((p) => finite(p.t))
    .sort((a, b) => a.t - b.t);
}
export function segments(points, maxGap = 10000) {
  const out = [];
  let run = [];
  for (const p of points) {
    const prev = run.at(-1);
    if (
      p.v === null ||
      (prev && (p.t - prev.t > maxGap || p.frequency !== prev.frequency))
    ) {
      if (run.length) out.push(run);
      run = [];
    }
    if (p.v !== null) run.push(p);
  }
  if (run.length) out.push(run);
  return out;
}
