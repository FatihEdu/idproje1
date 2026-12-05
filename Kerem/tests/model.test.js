import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  key,
  weatherIcon,
  temperature,
  citiesWithData,
  recordStatus,
  chartSeries,
  segments,
  stamp,
} from "../src/model.js";
import { geometryModel } from "../src/map.js";
const names = JSON.parse(
  readFileSync(new URL("../assets/cities.json", import.meta.url)),
);
test("81 unique cities and Turkish folding", () => {
  assert.equal(names.length, 81);
  assert.equal(new Set(names.map(key)).size, 81);
  assert.equal(key("İSTANBUL"), "istanbul");
  assert.equal(key("Hakkâri"), "hakkari");
});
test("missing, zero, review and disconnected", () => {
  const e = citiesWithData(names, [{ sehir: "Istanbul", sicaklik: 0 }]);
  assert.equal(e.find((x) => x.name === "İstanbul").record.sicaklik, 0);
  assert.equal(e.filter((x) => x.record === null).length, 80);
  assert.equal(temperature(null), "—");
  assert.equal(temperature(0), "0 °C");
  assert.match(recordStatus({ stale: true }), /Eski/);
  assert.match(recordStatus({ inceleme_bayragi: true }), /İnceleme/);
  assert.match(recordStatus({}, false), /Bağlantı/);
});
test("weather lexicon ordering", () => {
  for (const [v, k] of [
    ["Karla Karışık Yağmurlu", "sleet"],
    ["Kar Yağışlı", "snow"],
    ["Sağanak Yağışlı", "rain"],
    ["Parçalı ve Çok Bulutlu", "partly"],
    ["Açık", "sun"],
    ["bilinmiyor", "unknown"],
    ["Fırtına", "storm"],
  ])
    assert.equal(weatherIcon(v), k);
});
test("timestamps without timezone not reinterpreted", () =>
  assert.match(stamp("2026-12-05T12:00:00"), /saat dilimi/));
test("chart gaps, zero, frequency change and missing", () => {
  const row = (t, v, f = 100000, valid = true) => ({
    received_at_utc: new Date(t).toISOString(),
    snr_raw: v,
    frequency_khz: f,
    fm_valid: valid,
  });
  const p = chartSeries(
    [
      row(1000, 0),
      row(2000, 5),
      row(3000, 0, 100000, false),
      row(4000, 12),
      row(5000, 15, 101000),
      row(30000, 21, 101000),
    ],
    "snr_raw",
  );
  assert.equal(p[0].v, 0);
  assert.equal(p[2].v, null);
  assert.deepEqual(
    segments(p).map((r) => r.length),
    [2, 1, 1, 1],
  );
});
const fixture = () => ({
  type: "FeatureCollection",
  features: names.map((n, i) => {
    const x = 26 + (i % 9),
      y = 36 + Math.floor(i / 9) * 0.5;
    return {
      properties: { il_adi: n },
      geometry: {
        type: "Polygon",
        coordinates: [
          [
            [x, y],
            [x + 0.1, y],
            [x + 0.1, y + 0.1],
            [x, y + 0.1],
            [x, y],
          ],
        ],
      },
    };
  }),
});
test("map renderer model with synthetic test-only 81 polygons", () => {
  const m = geometryModel(fixture(), names);
  assert.equal(m.length, 81);
  assert.ok(
    m.every((p) => p.d.startsWith("M") && p.center.every(Number.isFinite)),
  );
});
test("reject incomplete and duplicate map", () => {
  const f = fixture();
  f.features.pop();
  assert.throws(() => geometryModel(f, names), /81 il/);
  f.features.push(f.features[0]);
  assert.throws(() => geometryModel(f, names), /yinelenen/);
});
