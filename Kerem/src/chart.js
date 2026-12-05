import { chartSeries, segments } from "./model.js";
const ns = "http://www.w3.org/2000/svg";
function element(t, attrs = {}, label) {
  const e = document.createElementNS(ns, t);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (label != null) e.textContent = label;
  return e;
}
export function drawChart(svg, rows, metric) {
  const p = chartSeries(rows, metric),
    valid = p.filter((x) => x.v !== null);
  svg.replaceChildren();
  if (!valid.length) {
    svg.append(
      element(
        "text",
        { x: 360, y: 100, "text-anchor": "middle" },
        "Geçerli ölçüm yok",
      ),
    );
    return;
  }
  let min = Math.min(...valid.map((x) => x.v)),
    max = Math.max(...valid.map((x) => x.v));
  if (metric === "snr_raw") {
    min = Math.min(min, 15);
    max = Math.max(max, 20);
  }
  if (min === max) {
    min--;
    max++;
  }
  const pad = (max - min) * 0.08;
  min -= pad;
  max += pad;
  const a = p[0].t,
    b = Math.max(a + 1000, p.at(-1).t);
  const x = (t) => 56 + ((t - a) / (b - a)) * 644,
    y = (v) => 168 - ((v - min) / (max - min)) * 138;
  for (let i = 0; i < 5; i++) {
    const n = min + ((max - min) * i) / 4;
    svg.append(
      element("line", { x1: 56, y1: y(n), x2: 700, y2: y(n), stroke: "#ddd" }),
      element(
        "text",
        { x: 48, y: y(n) + 4, "text-anchor": "end", "font-size": 10 },
        n.toFixed(1),
      ),
    );
  }
  if (metric === "snr_raw")
    for (const n of [15, 20])
      svg.append(
        element("line", {
          x1: 56,
          x2: 700,
          y1: y(n),
          y2: y(n),
          stroke: "#888",
          "stroke-dasharray": "4 4",
        }),
      );
  for (const run of segments(p)) {
    svg.append(
      element("polyline", {
        points: run.map((q) => `${x(q.t)},${y(q.v)}`).join(" "),
        stroke: "#333",
        "stroke-width": 1.5,
        fill: "none",
      }),
    );
    for (const q of run) {
      const c = element("circle", {
        cx: x(q.t),
        cy: y(q.v),
        r: 2.5,
        fill: "#333",
      });
      c.append(
        element(
          "title",
          {},
          `${new Date(q.t).toLocaleString("tr-TR")} | ${q.v} | ${q.frequency ?? "—"} kHz`,
        ),
      );
      svg.append(c);
    }
  }
  for (const t of [a, b])
    svg.append(
      element(
        "text",
        {
          x: x(t),
          y: 190,
          "text-anchor": t === a ? "start" : "end",
          "font-size": 10,
        },
        new Date(t).toLocaleTimeString("tr-TR", {
          timeZone: "Europe/Istanbul",
        }),
      ),
    );
}
