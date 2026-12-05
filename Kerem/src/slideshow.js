// The complete province list rotates independently from the fixed map.
import { key } from "./model.js";
export const SLIDE_MS = 6000;
export const SLIDE_SIZE = 5;
export const FIRST_CITIES = [
  "İstanbul",
  "İzmir",
  "Trabzon",
  "Ankara",
  "Antalya",
];
export const MAP_CITIES = [
  ...FIRST_CITIES,
  "Bursa",
  "Samsun",
  "Erzurum",
  "Diyarbakır",
  "Konya",
  "Gaziantep",
];
const priority = new Map(FIRST_CITIES.map((name, i) => [key(name), i]));
export function orderedCities(entries) {
  return [...entries].sort(
    (a, b) =>
      (priority.get(key(a.name)) ?? FIRST_CITIES.length) -
        (priority.get(key(b.name)) ?? FIRST_CITIES.length) ||
      a.name.localeCompare(b.name, "tr"),
  );
}
// Include only observed weather records on the map, never invented temperatures.
export function fixedMapEntries(entries) {
  const by = new Map(entries.map((e) => [key(e.name), e]));
  return MAP_CITIES.map((name) => by.get(key(name))).filter(
    (e) => e?.record != null,
  );
}
export class CitySlideshow {
  constructor() {
    this.index = 0;
    this.entries = [];
  }
  update(entries) {
    this.entries = orderedCities(entries);
    if (this.index >= this.total) this.index = 0;
    return this.current();
  }
  get total() {
    return Math.ceil(this.entries.length / SLIDE_SIZE);
  }
  current() {
    return {
      index: this.index,
      total: this.total,
      entries: this.entries.slice(
        this.index * SLIDE_SIZE,
        (this.index + 1) * SLIDE_SIZE,
      ),
    };
  }
  advance() {
    this.index = this.total ? (this.index + 1) % this.total : 0;
    return this.current();
  }
}
