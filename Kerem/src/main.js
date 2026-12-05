import { Api } from "./api.js";
import { defaultBackendOrigin } from "./config.js";
import { Session } from "./session.js";
import { normalizePoint, formatValue } from "./store.js";
import {
  key,
  weatherIcon,
  weatherSymbols,
  temperature,
  stamp,
  citiesWithData,
  recordStatus,
} from "./model.js";
import { geometryModel, drawMap } from "./map.js";
import { drawChart } from "./chart.js";
const $ = (id) => document.getElementById(id);
const text = (id, v) => {
  $(id).textContent = v ?? "—";
};
const json = (id, v) => text(id, v == null ? "—" : JSON.stringify(v, null, 2));
let api,
  session,
  state,
  names = [],
  geometry = [],
  offset = 0,
  historyRows = [],
  historyAt = null;
const gens = {};
let sessionId = 0,
  cityRenderKey = null;
const online = () => state?.rest === "ok" || state?.connection === "open";
const labels = {
  idle: "Kapalı",
  open: "Bağlı",
  connecting: "Bağlanıyor",
  reconnecting: "Yeniden bağlanıyor",
  error: "Hata",
  ok: "Başarılı",
};
function table(id, items) {
  const frag = document.createDocumentFragment();
  for (const row of items) {
    const tr = document.createElement("tr");
    for (const value of row) {
      const td = document.createElement("td");
      if (value instanceof Node) td.append(value);
      else td.textContent = formatValue(value);
      tr.append(td);
    }
    frag.append(tr);
  }
  $(id).replaceChildren(frag);
}
function fields(id, pairs) {
  const frag = document.createDocumentFragment();
  for (const [label, value] of pairs) {
    const dt = document.createElement("dt"),
      dd = document.createElement("dd");
    dt.textContent = label;
    dd.textContent = formatValue(value);
    frag.append(dt, dd);
  }
  $(id).replaceChildren(frag);
}
function btn(label, fn) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = label;
  b.addEventListener("click", fn);
  return b;
}
async function query(group, task, success, failure) {
  const g = (gens[group] ?? 0) + 1;
  gens[group] = g;
  const sid = sessionId;
  const valid = () => gens[group] === g && sid === sessionId;
  if (!api) {
    failure(new Error("Önce backend bağlantısı kur."));
    return;
  }
  try {
    const r = await task(api);
    if (valid()) success(r);
  } catch (e) {
    if (valid()) failure(e);
  }
}
function selectCity(name) {
  $("city").value = name;
  renderCities();
  loadCity();
}
function renderCities() {
  const renderKey = JSON.stringify([
    names,
    state?.summary?.cities,
    $("city-search").value,
    $("only-data").checked,
    $("city").value,
    geometry.length,
    online(),
  ]);
  if (renderKey === cityRenderKey) {
    const total = names.length
      ? citiesWithData(names, state?.summary?.cities).filter((e) => e.record)
          .length
      : 0;
    const fresh = citiesWithData(names, state?.summary?.cities).filter(
      (e) => e.record && !e.record.stale && !e.record.inceleme_bayragi,
    ).length;
    text(
      "coverage",
      `${total}/81 il için kayıt · ${online() ? fresh + " güncel ve inceleme işareti olmayan kayıt" : "bağlantı doğrulanmadı"} · Son eşitleme: ${stamp(state?.lastSync)}`,
    );
    return;
  }
  cityRenderKey = renderKey;
  const entries = citiesWithData(names, state?.summary?.cities);
  const q = key($("city-search").value),
    only = $("only-data").checked;
  const total = entries.filter((e) => e.record).length;
  const fresh = entries.filter(
    (e) => e.record && !e.record.stale && !e.record.inceleme_bayragi,
  ).length;
  text(
    "coverage",
    `${total}/81 il için kayıt · ${online() ? fresh + " güncel ve inceleme işareti olmayan kayıt" : "bağlantı doğrulanmadı"} · Son eşitleme: ${stamp(state?.lastSync)}`,
  );
  table(
    "cities",
    entries
      .filter((e) => key(e.name).includes(q) && (!only || e.record))
      .map(({ name, record: r }) => [
        btn(name, () => selectCity(name)),
        r ? `${weatherSymbols[weatherIcon(r.durum)]} ${r.durum}` : "—",
        temperature(r?.sicaklik),
        temperature(r?.en_dusuk_sicaklik),
        temperature(r?.en_yuksek_sicaklik),
        recordStatus(r, online()),
        stamp(r?.received_at_utc),
      ]),
  );
  if (geometry.length)
    drawMap($("map"), geometry, entries, $("city").value, selectCity, online());
}
function renderHistory() {
  const live = $("range").value === "live",
    rows = live ? (state?.history ?? []) : historyRows;
  text(
    "history-status",
    `${rows.length} kayıt · ${live ? "Canlı son kayıtlar" : `Sorgu zamanı: ${stamp(historyAt)}; en çok 2000 kayıt`} ${online() ? "" : "· Bağlantı doğrulanmadı"}`,
  );
  drawChart($("snr-chart"), rows, "snr_raw");
  drawChart($("rssi-chart"), rows, "rssi_raw");
  table(
    "history",
    rows
      .slice(-120)
      .reverse()
      .map((r) => [
        stamp(r.received_at_utc),
        r.frequency_khz,
        r.snr_raw,
        r.rssi_raw,
        r.snr_quality,
      ]),
  );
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
  text(
    "status",
    `REST: ${labels[s.rest] ?? s.rest} | WebSocket: ${labels[s.connection] ?? s.connection}\nSon başarılı REST: ${stamp(s.lastSync)} | Son canlı olay: ${stamp(s.lastEvent)} | Olay: ${s.receivedEvents}\n${s.error ?? ""} ${s.protocolError ?? ""}`,
  );
  text("warning", d?.uyari ?? "");
  text(
    "radio-status",
    !r
      ? "FM/GPS kaydı yok"
      : `${!online() ? "Bağlantı doğrulanmadı / son kayıt" : t.stale ? "Eski kayıt" : (t.status ?? "—")} · Alınma: ${stamp(r.received_at_utc)} · Yaş (son API): ${t.age_seconds ?? "—"} sn`,
  );
  fields("radio-fields", [
    [
      "Frekans (MHz)",
      f?.valid && f.frequency_khz != null ? f.frequency_khz / 1000 : null,
    ],
    ["FM ölçümü geçerli", f?.valid],
    ["SNR (ham)", f?.valid ? f.snr_raw : null],
    ["RSSI (ham)", f?.valid ? f.rssi_raw : null],
    [
      "SNR kalitesi",
      { bad: "Zayıf", medium: "Orta", good: "İyi" }[f?.snr_quality],
    ],
    ["FM ölçüm yaşı (ms)", f?.status_age_ms],
    ["RDS durumu", f?.rds_state],
    ["RDS PS", f?.rds?.ps],
    ["RDS RT", f?.rds?.rt],
    ["RDS PI", f?.rds?.pi],
    ["RDS ECC", f?.rds?.ecc],
    ["GPS konumu geçerli", g?.position_valid],
    ["Enlem", g?.position_valid ? g.latitude : null],
    ["Boylam", g?.position_valid ? g.longitude : null],
    ["Doğruluk (m)", g?.accuracy_m],
    ["GPS ölçüm yaşı (ms)", g?.fix_age_ms],
    [
      "UTC tahmini (kaynak)",
      g?.time_estimate_usable ? g.time_estimated_utc : null,
    ],
    ["Zaman kalitesi", g?.time_quality],
    ["Zaman kullanılabilir", g?.time_estimate_usable],
    ["Zaman kaynağı", g?.time_source],
    ["Zaman referansı", g?.time_anchor_origin],
    ["Yetkili UTC", g?.time_is_authoritative_utc],
    ["Zaman doğruluk sınırı (ms)", g?.time_accuracy_bound_ms],
    ["Son doğrulama yaşı (ms)", g?.time_last_verified_sync_age_ms],
    ["Örnek ID", r?.sample_id],
    ["Gözlem zamanı", r?.observed_at_host_utc],
  ]);
  fields("bulletin-fields", [
    ["Kaynak istasyon", b?.kaynak_istasyon],
    ["Anons zamanı", stamp(b?.zaman)],
    ["Alınma (Türkiye saati)", stamp(b?.received_at_utc)],
    ["Durum", recordStatus(b, online())],
    ["Özet", b?.genel_ozet],
    ["Kesit ID", b?.kaynak_kesit_id],
    ["İş ID", b?.job_id],
    ["İnceleme", b?.inceleme_bayragi],
    ["STT (sn)", b?.performans?.stt_sn],
    ["Çıkarım (sn)", b?.performans?.cikarim_sn],
    ["Toplam (sn)", b?.performans?.toplam_sn],
    ["Doğrulama notları", b?.validation_notes],
  ]);
  text("transcript", b?.ham_transkript);
  json("bulletin", b);
  json("telemetry", t);
  json("logs", r?.errors);
  json("health", h);
  fields("health-fields", [
    ["Backend durumu", online() ? h?.status : "Bağlantı doğrulanmadı"],
    ["SQLite", h?.database_ok],
    ["Boş disk (MiB)", h?.disk_free_mib],
    ["Disk uyarısı", h?.disk_low],
    ["Çalışma süresi (sn)", h?.uptime_seconds],
    ["Bültenler", h?.counts?.bulletins],
    ["Tahminler", h?.counts?.forecasts],
    ["İller", h?.counts?.cities],
    ["Telemetri", h?.counts?.telemetry_samples],
    ["Telemetri yayıncıları", h?.live_connections?.telemetry_publishers],
    ["Dashboard aboneleri", h?.live_connections?.dashboard_subscribers],
    ["Son bülten", stamp(h?.last_bulletin_received_utc)],
    ["Son telemetri", stamp(h?.last_telemetry_received_utc)],
    ["Backend saat UTC", h?.server_time_utc],
  ]);
  renderCities();
  renderHistory();
}
function loadCity() {
  const n = $("city").value;
  text("city-status", `${n}: sorgulanıyor`);
  json("city-detail", null);
  query(
    "city",
    (a) => a.city(n),
    (r) => {
      text(
        "city-status",
        `${r.history.length} kayıt · sorgu: ${stamp(Date.now())}`,
      );
      json("city-detail", r);
    },
    (e) =>
      text("city-status", e.status === 404 ? `${n}: kayıt yok` : e.message),
  );
}
function loadHistory() {
  const range = $("range").value;
  historyRows = [];
  historyAt = null;
  renderHistory();
  if (range === "live") {
    gens.history = (gens.history ?? 0) + 1;
    return;
  }
  text("history-status", "Sorgulanıyor…");
  query(
    "history",
    (a) => a.history({ minutes: Number(range), limit: 2000 }),
    (r) => {
      historyRows = r.items.map(normalizePoint).filter(Boolean);
      historyAt = Date.now();
      renderHistory();
    },
    (e) => text("history-status", e.message),
  );
}
function loadBulletin(id) {
  json("bulletin-detail", null);
  query(
    "bulletin",
    (a) => a.bulletin(id),
    (r) => json("bulletin-detail", r),
    (e) => text("bulletin-detail", e.message),
  );
}
function loadArchive() {
  const filter = $("review").value;
  text("archive-status", "Sorgulanıyor…");
  $("prev").disabled = $("next").disabled = true;
  table("bulletin-list", []);
  query(
    "archive",
    (a) =>
      a.bulletins({
        offset,
        limit: 20,
        sehir: $("bulletin-city").value.trim() || null,
        inceleme_bayragi: filter || null,
      }),
    (r) => {
      offset = r.offset;
      text(
        "archive-status",
        `${r.total} kayıt · ${r.items.length ? offset + 1 : 0}–${offset + r.items.length} · ${stamp(Date.now())}`,
      );
      table(
        "bulletin-list",
        r.items.map((b) => [
          btn(String(b.id), () => loadBulletin(b.id)),
          b.kaynak_istasyon,
          stamp(b.received_at_utc),
          b.tahmin_sayisi,
          b.inceleme_bayragi,
        ]),
      );
      $("prev").disabled = offset === 0;
      $("next").disabled = offset + r.items.length >= r.total;
    },
    (e) => text("archive-status", e.message),
  );
}
function resetDetails() {
  sessionId++;
  historyRows = [];
  historyAt = null;
  offset = 0;
  json("city-detail", null);
  json("bulletin-detail", null);
  table("bulletin-list", []);
  text("archive-status", "Aramak için düğmeye bas.");
  text("city-status", "Geçmişi getir düğmesine bas.");
  $("range").value = "live";
  $("prev").disabled = $("next").disabled = true;
}
function connectBackend() {
  try {
    const next = new Api($("origin").value);
    session?.stop();
    resetDetails();
    api = next;
    session = new Session(api, render);
    session.start();
  } catch (err) {
    text("status", err.message);
  }
}
$("connect").addEventListener("submit", (e) => {
  e.preventDefault();
  connectBackend();
});
$("disconnect").addEventListener("click", () => {
  session?.stop();
  api = null;
  sessionId++;
  if (session) render({ ...session.state, connection: "idle", rest: "idle" });
});
$("city").addEventListener("change", () => selectCity($("city").value));
$("city-refresh").onclick = loadCity;
$("city-search").oninput = renderCities;
$("only-data").onchange = renderCities;
$("range").onchange = loadHistory;
$("history-refresh").onclick = loadHistory;
$("bulletin-refresh").onclick = () => {
  offset = 0;
  loadArchive();
};
$("prev").onclick = () => {
  offset = Math.max(0, offset - 20);
  loadArchive();
};
$("next").onclick = () => {
  offset += 20;
  loadArchive();
};
addEventListener("pagehide", () => session?.stop());
function setGeometry(data) {
  geometry = geometryModel(data, names);
  cityRenderKey = null;
  text(
    "map-status",
    "81 il geometrisi doğrulandı (yerel). Harita resmi sınır tespiti için kullanılmaz.",
  );
  renderCities();
}
$("geometry").onchange = async (e) => {
  try {
    const f = e.target.files[0];
    if (!f) return;
    if (f.size > 20_000_000) throw Error("20 MB üzeri dosya kabul edilmez.");
    setGeometry(JSON.parse(await f.text()));
  } catch (err) {
    text("map-status", `Harita dosyası hatası: ${err.message}`);
  }
};
async function init() {
  resetDetails();
  try {
    const r = await fetch("./assets/cities.json");
    if (!r.ok) throw Error("Şehir listesi yüklenemedi");
    names = await r.json();
    if (names.length !== 81) throw Error("81 il listesi gerekli");
    for (const n of [...names].sort((a, b) => a.localeCompare(b, "tr"))) {
      const o = document.createElement("option");
      o.value = o.textContent = n;
      $("city").append(o);
    }
    $("city").value = "İstanbul";
    renderCities();
    renderHistory();
    try {
      const r = await fetch("./assets/turkiye_iller.geojson");
      if (!r.ok) throw Error("Yerel geometri henüz eklenmedi");
      setGeometry(await r.json());
    } catch (e) {
      text(
        "map-status",
        `${e.message}. İl tablosu çalışır. GeoJSON dosyasını seç veya README'deki adımı uygula.`,
      );
    }
  } catch (e) {
    text("map-status", e.message);
  }
}
$("origin").value = defaultBackendOrigin(location);
init();
connectBackend();
addEventListener("pageshow", (e) => {
  if (e.persisted && api) connectBackend();
});
