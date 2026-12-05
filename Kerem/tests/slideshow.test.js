import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  CitySlideshow,
  SLIDE_MS,
  SLIDE_SIZE,
  FIRST_CITIES,
  MAP_CITIES,
  fixedMapEntries,
  orderedCities,
} from "../src/slideshow.js";
const names = JSON.parse(
  readFileSync(new URL("../assets/cities.json", import.meta.url), "utf8"),
);
const data = (n) =>
  names.slice(0, n).map((name, i) => ({ name, record: { sicaklik: i } }));
test("six seconds, five rows, partial final group and wrap", () => {
  const s = new CitySlideshow();
  assert.equal(SLIDE_MS, 6000);
  assert.equal(SLIDE_SIZE, 5);
  s.update(data(12));
  const expected = orderedCities(data(12));
  assert.deepEqual(s.current().entries, expected.slice(0, 5));
  assert.deepEqual(s.advance().entries, expected.slice(5, 10));
  assert.equal(s.advance().entries.length, 2);
  assert.equal(s.advance().index, 0);
});
test("missing records remain in the rotation, zero retained, empty input safe", () => {
  const s = new CitySlideshow();
  s.update([
    { name: "İstanbul", record: null },
    { name: "İzmir", record: { sicaklik: 0 } },
  ]);
  assert.equal(s.current().entries.length, 2);
  assert.equal(s.current().entries[0].record, null);
  assert.equal(s.current().entries[1].record.sicaklik, 0);
  s.update([]);
  assert.equal(s.advance().total, 0);
});
test("live data updates preserve page and update values", () => {
  const s = new CitySlideshow();
  s.update(data(11));
  s.advance();
  s.advance();
  s.update(data(11).map((e) => ({ ...e, record: { sicaklik: 42 } })));
  assert.equal(s.current().index, 2);
  assert.equal(s.current().entries[0].record.sicaklik, 42);
  s.update(data(3));
  assert.equal(s.current().index, 0);
});
test("all 81 actual provinces visited once in 17 groups, first five as approved", () => {
  const s = new CitySlideshow(),
    rows = names.map((name) => ({ name, record: null }));
  s.update(rows);
  assert.deepEqual(
    s.current().entries.map((e) => e.name),
    FIRST_CITIES,
  );
  const visited = [];
  for (let i = 0; i < 17; i++) {
    visited.push(...s.current().entries.map((e) => e.name));
    s.advance();
  }
  assert.equal(visited.length, 81);
  assert.equal(new Set(visited).size, 81);
  assert.deepEqual(new Set(visited), new Set(names));
  assert.equal(s.current().index, 0);
});
test("map selection is a separate fixed set, independent from the rotating page", () => {
  const s = new CitySlideshow(),
    rows = names.map((name) => ({ name, record: { sicaklik: 3 } }));
  s.update(rows);
  const fixed = fixedMapEntries(rows);
  assert.deepEqual(
    fixed.map((e) => e.name),
    MAP_CITIES,
  );
  for (let i = 0; i < 17; i++) {
    s.advance();
    assert.deepEqual(fixedMapEntries(rows), fixed);
  }
  assert.ok(
    !fixedMapEntries(
      rows.map((e) => (e.name === "İstanbul" ? { ...e, record: null } : e)),
    ).some((e) => e.name === "İstanbul"),
  );
});
test("new observations update current row without reordering or resetting slideshow", () => {
  const s = new CitySlideshow(),
    rows = names.map((name) => ({ name, record: null }));
  s.update(rows);
  s.advance();
  const before = s.current().entries.map((e) => e.name);
  s.update(
    rows.map((e) =>
      e.name === before[0] ? { ...e, record: { sicaklik: 0 } } : e,
    ),
  );
  assert.equal(s.current().index, 1);
  assert.deepEqual(
    s.current().entries.map((e) => e.name),
    before,
  );
  assert.equal(s.current().entries[0].record.sicaklik, 0);
});
