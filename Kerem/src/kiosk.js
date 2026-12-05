import { Api } from "./api.js";
import { defaultBackendOrigin } from "./config.js";
import { Session } from "./session.js";
import { formatValue } from "./store.js";
import {
  citiesWithData,
  stamp,
  recordStatus,
  finite,
  temperature,
  weatherIcon,
} from "./model.js";
import { geometryModel } from "./map.js";
import { drawKioskMap, drawKioskChart, legendIcon } from "./kiosk-view.js";
import { CitySlideshow, SLIDE_MS, fixedMapEntries } from "./slideshow.js";
const slides = new CitySlideshow();
let slideTimer = null,
  slideKey = "";
const $ = (id) => document.getElementById(id),
  text = (id, v) => {
    $(id).textContent = v ?? "—";
  };
let state = null,
  names = [],
  geometry = [],
  mapKey = "",
  chartKey = "",
  session;
function fit() {
  const scale = Math.min(innerWidth / 1600, innerHeight / 900);
  $("screen").style.setProperty("--scale", String(scale));
}
addEventListener("resize", fit);
fit();
const fmt = (x) => formatValue(x);
const labels = {
  idle: "Kapalı",
  open: "Bağlı",
  connecting: "Bağlanıyor",
  reconnecting: "Yeniden bağlanıyor",
  error: "Hata",
  ok: "Başarılı",
};
function fields(id, pairs) {
  const frag = document.createDocumentFragment();
  for (const [name, value, style] of pairs) {
    const dt = document.createElement("dt"),
      dd = document.createElement("dd");
    dt.textContent = name;
    dd.textContent = fmt(value);
    if (style) dd.className = style;
    frag.append(dt, dd);
  }
  $(id).replaceChildren(frag);
}
function statuses(rows) {
  const frag = document.createDocumentFragment();
  for (const [name, value, kind] of rows) {
    const row = document.createElement("div"),
      label = document.createElement("span"),
      val = document.createElement("span"),
      dot = document.createElement("i");
    row.className = `system-row status-${kind}`;
    label.textContent = name;
    dot.className = "status-dot";
    val.append(dot, document.createTextNode(value));
    row.append(label, val);
    frag.append(row);
  }
  $("system-status").replaceChildren(frag);
}
function renderSlide(online) {
  const { index, total, entries } = slides.current();
  text(
    "slide-page",
    total ? `${index + 1} / ${total} · Otomatik 6 sn` : "İl listesi yükleniyor",
  );
  const nextKey = JSON.stringify([
    index,
    total,
    entries.map(({ name, record: r }) => [
      name,
      r?.sicaklik,
      r?.en_dusuk_sicaklik,
      r?.en_yuksek_sicaklik,
      r?.durum,
      r?.stale,
      r?.inceleme_bayragi,
      !!r,
    ]),
    online,
  ]);
  if (slideKey === nextKey) return;
  slideKey = nextKey;
  const progress = document.createDocumentFragment();
  for (let i = 0; i < total; i++) {
    const dot = document.createElement("i");
    if (i === index) dot.className = "active";
    progress.append(dot);
  }
  $("slide-progress").replaceChildren(progress);
  const frag = document.createDocumentFragment();
  for (const { name, record: r } of entries) {
    const item = document.createElement("div"),
      body = document.createElement("div"),
      title = document.createElement("strong"),
      detail = document.createElement("span"),
      temp = document.createElement("b");
    const stale = !!r && (!online || r.stale || r.inceleme_bayragi);
    item.className =
      "slide-city" + (stale ? " city-stale" : !r ? " city-missing" : "");
    item.setAttribute("aria-label", `${name}: ${recordStatus(r, online)}`);
    title.textContent = name + (stale ? " *" : "");
    detail.textContent = !r ? "Veri yok" : (r.durum ?? "Durum bilinmiyor");
    temp.textContent = temperature(r?.sicaklik);
    body.append(title, detail);
    item.append(legendIcon(weatherIcon(r?.durum)), body, temp);
    frag.append(item);
  }
  if (!entries.length) {
    const empty = document.createElement("span");
    empty.className = "slide-empty";
    empty.textContent = "FM yayınından meteorolojik veri bekleniyor.";
    frag.append(empty);
  }
  $("slide-cities").replaceChildren(frag);
}
function startSlides() {
  clearInterval(slideTimer);
  slideTimer = setInterval(() => {
    slides.advance();
    renderSlide(state?.rest === "ok" || state?.connection === "open");
  }, SLIDE_MS);
}
function render(s) {
  state = s;
  const d = s.summary,
    t = d?.telemetry,
    r = t?.sample,
    f = r?.fm,
    g = r?.gps,
    b = d?.latest_bulletin,
    h = d?.health;
  const online = s.rest === "ok" || s.connection === "open",
    both = s.rest === "ok" && s.connection === "open",
    fresh = online && r && !t.stale,
    good = both && h?.status === "ok" && h?.database_ok === true;
  const kind = good
    ? "good"
    : online
      ? "pending"
      : s.rest === "error"
        ? "bad"
        : "pending";
  $("overall").className = `indicator ${kind}`;
  text(
    "overall-text",
    good
      ? "Sistem Çevrimiçi"
      : online
        ? "Kısmi bağlantı"
        : s.rest === "error"
          ? "Bağlantı kesildi"
          : "Bağlanıyor",
  );
  text("last-update", stamp(s.lastSync));
  text(
    "warning",
    d?.uyari ??
      "Eğitim amaçlı FM özeti; resmî meteorolojik uyarıların yerine geçmez.",
  );
  const entries = citiesWithData(names, d?.cities),
    count = entries.filter((e) => e.record).length,
    valid = entries.filter(
      (e) => e.record && !e.record.stale && !e.record.inceleme_bayragi,
    ).length;
  const fixed = fixedMapEntries(entries);
  const mapStamp = fixed.reduce((latest, e) => {
    const v = Date.parse(e.record?.received_at_utc);
    return Number.isFinite(v) && v > latest ? v : latest;
  }, 0);
  text("map-update", `Harita güncelleme: ${stamp(mapStamp)}`);
  text(
    "coverage",
    `${count}/81 il için kayıt · ${online ? valid + " güncel kayıt" : "Bağlantı doğrulanmadı; son kayıtlar"} · * Eski / inceleme gerekli / bağlantı yok`,
  );
  const markerKey = JSON.stringify([
    geometry.length,
    fixed.map(({ name, record: r }) => [
      name,
      r.sicaklik,
      r.durum,
      r.stale,
      r.inceleme_bayragi,
      r.received_at_utc,
    ]),
    online,
  ]);
  if (geometry.length && mapKey !== markerKey) {
    drawKioskMap($("map"), geometry, fixed, online);
    mapKey = markerKey;
  }
  slides.update(entries);
  renderSlide(online);
  const snr = f?.valid === true && finite(f.snr_raw) ? f.snr_raw : null,
    rssi = f?.valid === true && finite(f.rssi_raw) ? f.rssi_raw : null;
  const pos =
    g?.position_valid && finite(g.latitude) && finite(g.longitude)
      ? `${g.latitude.toFixed(4)}°, ${g.longitude.toFixed(4)}°${finite(g.accuracy_m) ? ` (±${g.accuracy_m} m)` : ""}`
      : null;
  const quality = { bad: "Zayıf", medium: "Orta", good: "İyi" }[f?.snr_quality];
  fields("radio-fields", [
    [
      "FM frekansı",
      f?.valid && finite(f.frequency_khz)
        ? `${f.frequency_khz / 1000} MHz`
        : null,
    ],
    [
      "SNR (ham)",
      snr == null ? null : `${snr}${quality ? " · " + quality : ""}`,
      fresh && quality === "İyi" ? "value-good" : fresh ? "value-warn" : "",
    ],
    ["RSSI (ham)", rssi, fresh ? "value-good" : ""],
    ["RDS PS", f?.valid ? f.rds?.ps : null],
    ["RDS RT", f?.valid ? f.rds?.rt : null],
    ["GPS konumu", pos],
    ["Son güncelleme", stamp(r?.received_at_utc)],
  ]);
  text(
    "radio-meta",
    !r
      ? "FM/GPS verisi bekleniyor."
      : `${!online ? "Bağlantı doğrulanmadı · son kayıt" : t.stale ? "Eski kayıt" : f?.valid ? "Güncel ölçüm" : "FM ölçümü geçersiz"} · GPS: ${g?.position_valid ? "Geçerli" : "Geçersiz"} · RDS PI: ${fmt(f?.rds?.pi)} / ECC: ${fmt(f?.rds?.ecc)} · UTC: ${g?.time_is_authoritative_utc ? "yetkili" : "yetkili değil"}`,
  );
  text(
    "transcript",
    b?.ham_transkript || b?.genel_ozet || "Henüz hava durumu bülteni alınmadı.",
  );
  text(
    "bulletin-summary",
    b?.genel_ozet && b.ham_transkript ? `Özet: ${b.genel_ozet}` : "",
  );
  text("bulletin-time", `Bülten saati: ${stamp(b?.zaman)}`);
  text("bulletin-source", `Kaynak: ${b?.kaynak_istasyon ?? "—"}`);
  const perf = b?.performans;
  text(
    "bulletin-status",
    b
      ? `${recordStatus(b, online)} · ${b.tahminler?.length ?? "—"} tahmin · Alınma: ${stamp(b.received_at_utc)}${finite(perf?.toplam_sn) ? ` · İşlem ${perf.toplam_sn} sn` : ""}`
      : "",
  );
  for (const [id, v] of [
    ["snr", snr],
    ["rssi", rssi],
  ]) {
    text(`${id}-now`, `${fresh ? "Anlık" : "Son kayıt"}: ${fmt(v)}`);
    $(`${id}-now`).classList.toggle("stale", !fresh || v == null);
    text(
      `${id}-note`,
      `${s.history.length} kayıt · Ham değer${!online ? " · Bağlantı yok" : t?.stale ? " · Son ölçüm eski" : ""}`,
    );
  }
  const ck = JSON.stringify(s.history);
  if (ck !== chartKey) {
    chartKey = ck;
    drawKioskChart($("snr-chart"), s.history, "snr_raw");
    drawKioskChart($("rssi-chart"), s.history, "rssi_raw");
  }
  statuses([
    [
      "REST (API)",
      s.rest === "ok" ? "Bağlı (200 OK)" : (labels[s.rest] ?? "—"),
      s.rest === "ok" ? "good" : s.rest === "error" ? "bad" : "pending",
    ],
    [
      "WebSocket",
      labels[s.connection] ?? "—",
      s.connection === "open"
        ? "good"
        : s.connection === "error"
          ? "bad"
          : "pending",
    ],
    [
      "SQLite",
      !online
        ? "Doğrulanmadı"
        : h?.database_ok === true
          ? "Erişilebilir"
          : h?.database_ok === false
            ? "Hata"
            : "Bekleniyor",
      online && h?.database_ok === true
        ? "good"
        : online && h?.database_ok === false
          ? "bad"
          : "pending",
    ],
    [
      "Backend durumu",
      !online
        ? "Doğrulanmadı"
        : h?.status === "ok"
          ? "Çalışıyor"
          : (h?.status ?? "Bekleniyor"),
      online && h?.status === "ok" ? "good" : "pending",
    ],
  ]);
  text(
    "system-meta",
    h
      ? `${h.counts?.bulletins ?? 0} bülten · ${h.counts?.telemetry_samples ?? 0} ölçüm · ${h.live_connections?.dashboard_subscribers ?? 0} dashboard · Disk: ${h.disk_low ? "Düşük" : "Yeterli"}`
      : "Sistem bilgisi bekleniyor.",
  );
  const errors = Object.entries(r?.errors ?? {}).map(
    ([k, v]) => `${k}: ${fmt(v)}`,
  );
  text(
    "errors",
    [s.error, s.protocolError, ...errors].filter(Boolean).join(" · "),
  );
}
for (const el of document.querySelectorAll("[data-weather]"))
  el.prepend(legendIcon(el.dataset.weather));
async function loadMap() {
  try {
    const list = await fetch("./assets/cities.json");
    if (!list.ok) throw Error("İl listesi yok");
    names = await list.json();
    if (names.length !== 81) throw Error("81 il listesi gerekli");
    if (state) render(state);
    else {
      slides.update(citiesWithData(names, []));
      renderSlide(false);
    }
    startSlides();
    const geo = await fetch("./assets/turkiye_iller.geojson");
    if (!geo.ok)
      throw Error(
        "Yerel harita dosyası eksik. Kurulum: python scripts/fetch_map.py",
      );
    geometry = geometryModel(await geo.json(), names);
    $("map-message").hidden = true;
    mapKey = "";
    if (state) render(state);
  } catch (e) {
    text("map-message", e.message);
    if (state) render(state);
  }
}
function start() {
  session?.stop();
  const api = new Api(defaultBackendOrigin(location));
  session = new Session(api, render);
  session.start();
}
loadMap();
start();
addEventListener("pagehide", () => {
  session?.stop();
  clearInterval(slideTimer);
});
addEventListener("pageshow", (e) => {
  if (e.persisted) {
    start();
    startSlides();
  }
});
