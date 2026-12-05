import {
  key,
  weatherIcon,
  weatherSymbols,
  temperature,
  recordStatus,
} from "./model.js";
const ns = "http://www.w3.org/2000/svg";
export function geometryModel(data, names) {
  if (data?.type !== "FeatureCollection" || !Array.isArray(data.features))
    throw Error("GeoJSON FeatureCollection bekleniyor.");
  const canonical = new Map(names.map((n) => [key(n), n]));
  const result = [];
  let minX = Infinity,
    minY = Infinity,
    maxX = -Infinity,
    maxY = -Infinity;
  const seen = new Set();
  for (const f of data.features) {
    const p = f.properties ?? {};
    const name = canonical.get(
      key(p.il_adi ?? p.shapeName ?? p.name ?? p.NAME_1 ?? p.name_tr ?? p.Name),
    );
    if (!name || seen.has(name))
      throw Error("Eşleşmeyen veya yinelenen il: " + JSON.stringify(p));
    seen.add(name);
    const g = f.geometry;
    const polys =
      g?.type === "Polygon"
        ? [g.coordinates]
        : g?.type === "MultiPolygon"
          ? g.coordinates
          : null;
    if (!Array.isArray(polys) || !polys.length)
      throw Error("Geometri yok: " + name);
    const rings = [];
    let best = null,
      areaMax = -1;
    for (const poly of polys) {
      if (!Array.isArray(poly) || !poly.length) throw Error("Poligon hatası");
      for (let j = 0; j < poly.length; j++) {
        const ring = poly[j];
        if (!Array.isArray(ring) || ring.length < 4)
          throw Error("Halka hatası");
        const points = ring.map(([lon, lat]) => {
          if (
            !Number.isFinite(lon) ||
            !Number.isFinite(lat) ||
            lon < 24 ||
            lon > 46 ||
            lat < 34 ||
            lat > 44
          )
            throw Error("Türkiye dışında/geçersiz koordinat");
          const x = lon * Math.cos((39 * Math.PI) / 180),
            y = -lat;
          minX = Math.min(minX, x);
          maxX = Math.max(maxX, x);
          minY = Math.min(minY, y);
          maxY = Math.max(maxY, y);
          return [x, y];
        });
        rings.push(points);
        if (j === 0) {
          let a = 0,
            cx = 0,
            cy = 0;
          for (let i = 0; i < points.length - 1; i++) {
            const [x, y] = points[i],
              [u, v] = points[i + 1];
            const cross = x * v - u * y;
            a += cross;
            cx += (x + u) * cross;
            cy += (y + v) * cross;
          }
          if (Math.abs(a) > areaMax && Math.abs(a) > 1e-10) {
            areaMax = Math.abs(a);
            best = [cx / (3 * a), cy / (3 * a)];
          }
        }
      }
    }
    if (!best) throw Error("Geometri alanı yok: " + name);
    result.push({ name, rings, center: best });
  }
  if (seen.size !== names.length || names.length !== 81)
    throw Error(`81 il gerekli; eşleşen ${seen.size}.`);
  const scale = Math.min(960 / (maxX - minX), 440 / (maxY - minY));
  const project = ([x, y]) => [
    20 + (x - minX) * scale,
    20 + (y - minY) * scale,
  ];
  return result.map((r) => ({
    name: r.name,
    center: project(r.center),
    d: r.rings
      .map(
        (ring) =>
          ring
            .map(
              (p, i) =>
                `${i ? "L" : "M"}${project(p)
                  .map((n) => n.toFixed(2))
                  .join(",")}`,
            )
            .join(" ") + " Z",
      )
      .join(" "),
  }));
}
function el(t, attrs = {}) {
  const e = document.createElementNS(ns, t);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  return e;
}
export function drawMap(svg, model, entries, selected, onSelect, online) {
  const records = new Map(entries.map((e) => [e.name, e.record]));
  const layer = el("g");
  const marks = el("g", { "pointer-events": "none" });
  for (const p of model) {
    const r = records.get(p.name);
    const group = el("g", {
      tabindex: "0",
      role: "button",
      "aria-label": `${p.name}: ${r?.durum ?? "Veri yok"}, ${temperature(r?.sicaklik)}, ${recordStatus(r, online)}`,
    });
    const path = el("path", {
      d: p.d,
      fill: p.name === selected ? "#c3c3c3" : r ? "#e5e5e5" : "#fff",
      stroke: "#777",
      "stroke-width": ".8",
      "fill-rule": "evenodd",
    });
    const title = el("title");
    title.textContent = group.getAttribute("aria-label");
    group.append(path, title);
    group.addEventListener("click", () => onSelect(p.name));
    group.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        onSelect(p.name);
      }
    });
    layer.append(group);
    if (r) {
      const mark = el("text", {
        x: p.center[0],
        y: p.center[1],
        "font-size": "13",
        "text-anchor": "middle",
        fill: "#222",
      });
      mark.textContent = `${weatherSymbols[weatherIcon(r.durum)]} ${r.sicaklik ?? "—"}`;
      marks.append(mark);
    }
  }
  svg.replaceChildren(layer, marks);
}
