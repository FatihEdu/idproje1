import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  layoutMarkers,
  drawKioskChart,
  drawKioskMap,
} from "../src/kiosk-view.js";
const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
const js = readFileSync(new URL("../src/kiosk.js", import.meta.url), "utf8");
class Element {
  constructor(tag) {
    this.tag = tag;
    this.attrs = {};
    this.children = [];
  }
  setAttribute(k, v) {
    this.attrs[k] = v;
  }
  append(...nodes) {
    this.children.push(...nodes);
  }
  replaceChildren(...nodes) {
    this.children = nodes;
  }
}
globalThis.document = { createElementNS: (_, tag) => new Element(tag) };
function all(el) {
  return [el, ...el.children.flatMap(all)];
}
test("kiosk has no interactive HTML or explicit user click handlers", () => {
  assert.doesNotMatch(
    html,
    /<(?:a|button|input|select|textarea|details|summary|form|nav|iframe)\b/i,
  );
  assert.doesNotMatch(
    html,
    /\b(?:tabindex|onclick|onchange|contenteditable)\s*=/i,
  );
  assert.doesNotMatch(
    js,
    /addEventListener\(['"](?:click|keydown|pointerdown)|\.onclick\s*=/,
  );
  assert.match(js, /loadMap\(\);\s*start\(\)/);
});
test("marker layout stays within bounds and avoids rectangle overlaps", () => {
  const markers = layoutMarkers([
    { name: "İstanbul", center: [5, 5] },
    { name: "Kocaeli", center: [20, 20] },
    { name: "Ankara", center: [500, 250] },
    { name: "Van", center: [999, 479] },
  ]);
  for (const m of markers.filter((p) => !p.compact)) {
    assert.ok(m.x >= 0 && m.y >= 0 && m.x + m.w <= 1000 && m.y + m.h <= 480);
  }
  for (let i = 0; i < markers.length; i++)
    for (let j = i + 1; j < markers.length; j++) {
      const a = markers[i],
        b = markers[j];
      if (a.compact || b.compact) continue;
      assert.ok(
        a.x + a.w <= b.x ||
          b.x + b.w <= a.x ||
          a.y + a.h <= b.y ||
          b.y + b.h <= a.y,
      );
    }
});
test("map uses only received city records and no interactive SVG elements", () => {
  const svg = new Element("svg");
  drawKioskMap(
    svg,
    [
      { name: "İstanbul", center: [100, 100], d: "M1 1L2 2Z" },
      { name: "Ankara", center: [500, 200], d: "M2 2L3 3Z" },
    ],
    [
      {
        name: "İstanbul",
        record: { sicaklik: 0, durum: "Bulutlu", stale: false },
      },
      { name: "Ankara", record: null },
    ],
    true,
  );
  const nodes = all(svg);
  assert.ok(nodes.some((n) => n.textContent === "0 °C"));
  assert.ok(!nodes.some((n) => n.textContent === "Ankara"));
  assert.ok(!nodes.some((n) => n.attrs.tabindex || n.attrs.role === "button"));
});
test("chart breaks at invalid observations and does not draw invented samples", () => {
  const row = (t, v, valid = true) => ({
    received_at_utc: new Date(t).toISOString(),
    snr_raw: v,
    fm_valid: valid,
    frequency_khz: 103000,
  });
  const svg = new Element("svg");
  drawKioskChart(
    svg,
    [
      row(1000, 15),
      row(3000, 20),
      row(5000, null, false),
      row(7000, 25),
      row(9000, 30),
    ],
    "snr_raw",
  );
  assert.equal(all(svg).filter((x) => x.tag === "polyline").length, 2);
  drawKioskChart(svg, [], "snr_raw");
  assert.equal(all(svg).filter((x) => x.tag === "polyline").length, 0);
  assert.ok(all(svg).some((x) => x.textContent === "Geçerli ölçüm bekleniyor"));
});
