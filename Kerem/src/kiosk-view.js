import {
  chartSeries,
  segments,
  weatherIcon,
  temperature,
  finite,
  recordStatus,
} from "./model.js";
const ns = "http://www.w3.org/2000/svg";
export function svgEl(t, attrs = {}, label) {
  const e = document.createElementNS(ns, t);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
  if (label != null) e.textContent = label;
  return e;
}
export function weatherGlyph(kind, x = 0, y = 0, size = 32) {
  const root = svgEl("g", {
    transform: `translate(${x} ${y}) scale(${size / 32})`,
  });
  const add = (t, a) => root.append(svgEl(t, a));
  const sun = (cx, cy, r) => {
    add("circle", {
      cx,
      cy,
      r,
      fill: "#f9c521",
      stroke: "#e2a91a",
      "stroke-width": 0.7,
    });
    for (let i = 0; i < 8; i++) {
      const a = (i * Math.PI) / 4;
      add("line", {
        x1: cx + Math.cos(a) * (r + 2),
        y1: cy + Math.sin(a) * (r + 2),
        x2: cx + Math.cos(a) * (r + 5),
        y2: cy + Math.sin(a) * (r + 5),
        stroke: "#efb914",
        "stroke-width": 1.5,
        "stroke-linecap": "round",
      });
    }
  };
  const cloud = (fill = "#91a5b6", dy = 0) =>
    add("path", {
      d: `M7 ${23 + dy}a6 6 0 0 1-1-12 9 9 0 0 1 17-2 7 7 0 0 1 2 14Z`,
      fill,
    });
  const snow = (cx, cy, r) => {
    for (let i = 0; i < 3; i++) {
      const a = (i * Math.PI) / 3,
        dx = Math.cos(a),
        dy = Math.sin(a);
      add("line", {
        x1: cx - r * dx,
        y1: cy - r * dy,
        x2: cx + r * dx,
        y2: cy + r * dy,
        stroke: "#168fc7",
        "stroke-width": 1.8,
        "stroke-linecap": "round",
      });
      for (const sign of [-1, 1])
        for (const side of [-1, 1]) {
          const bx = cx + sign * r * 0.65 * dx,
            by = cy + sign * r * 0.65 * dy;
          add("line", {
            x1: bx,
            y1: by,
            x2: bx - sign * r * 0.25 * dx + side * r * 0.28 * -dy,
            y2: by - sign * r * 0.25 * dy + side * r * 0.28 * dx,
            stroke: "#168fc7",
            "stroke-width": 1.4,
            "stroke-linecap": "round",
          });
        }
    }
  };
  switch (kind) {
    case "sun":
      sun(16, 16, 9);
      break;
    case "partly":
      sun(12, 10, 6);
      cloud("#93a8ba", 4);
      break;
    case "cloud":
      cloud();
      break;
    case "rain":
    case "sleet":
    case "storm":
      cloud("#899eaf", -3);
      for (let i = 0; i < 3; i++)
        add("line", {
          x1: 10 + i * 6,
          y1: 23,
          x2: 7 + i * 6,
          y2: 29,
          stroke: "#168fc7",
          "stroke-width": 2.4,
          "stroke-linecap": "round",
        });
      if (kind === "storm")
        add("path", {
          d: "M19 17 14 25 19 25 15 32 26 22 20 22 24 17Z",
          fill: "#f9c521",
        });
      if (kind === "sleet") snow(25, 27, 4);
      break;
    case "snow":
      snow(16, 16, 12);
      break;
    case "fog":
      cloud("#a6b3bf", -5);
      for (let i = 0; i < 3; i++)
        add("line", {
          x1: 5,
          x2: 27,
          y1: 22 + i * 4,
          y2: 22 + i * 4,
          stroke: "#899ba9",
          "stroke-width": 2,
          "stroke-linecap": "round",
        });
      break;
    case "wind":
      for (let i = 0; i < 3; i++)
        add("path", {
          d: `M4 ${10 + i * 6}h18q7 0 4 -5`,
          fill: "none",
          stroke: "#7899af",
          "stroke-width": 2,
          "stroke-linecap": "round",
        });
      break;
    default:
      root.append(
        svgEl(
          "text",
          {
            x: 16,
            y: 23,
            "text-anchor": "middle",
            "font-size": 22,
            fill: "#8796a4",
          },
          "?",
        ),
      );
  }
  return root;
}
export function legendIcon(kind) {
  const svg = svgEl("svg", { viewBox: "0 0 32 32", "aria-hidden": "true" });
  svg.append(weatherGlyph(kind));
  return svg;
}
export function layoutMarkers(points, bounds = { w: 1000, h: 480 }) {
  const used = [];
  const result = [];
  const dense = points.length > 25;
  const w = dense ? 79 : 115,
    h = dense ? 29 : 48;
  const overlaps = (a, b) =>
    a.x < b.x + b.w + 3 &&
    a.x + a.w + 3 > b.x &&
    a.y < b.y + b.h + 3 &&
    a.y + a.h + 3 > b.y;
  for (const p of points) {
    const [cx, cy] = p.center;
    let best = null;
    for (const [dx, dy] of [
      [0, -h - 10],
      [0, 10],
      [w / 2 + 8, -h / 2],
      [-w / 2 - 8, -h / 2],
      [w * 0.55, -h - 8],
      [-w * 0.55, -h - 8],
      [w * 0.55, 8],
      [-w * 0.55, 8],
      [0, -2 * h - 13],
      [0, h + 13],
    ]) {
      const candidate = {
        x: Math.max(3, Math.min(bounds.w - w - 3, cx - w / 2 + dx)),
        y: Math.max(3, Math.min(bounds.h - h - 3, cy + dy)),
        w,
        h,
      };
      if (!used.some((b) => overlaps(candidate, b))) {
        best = candidate;
        break;
      }
    }
    if (best) {
      used.push(best);
      result.push({ ...p, ...best, dense });
    } else result.push({ ...p, dense, compact: true });
  }
  return result;
}
export function drawKioskMap(svg, geometry, entries, online) {
  const records = new Map(entries.map((e) => [e.name, e.record]));
  const defs = svgEl("defs");
  const filter = svgEl("filter", {
    id: "label-shadow",
    x: "-20%",
    y: "-20%",
    width: "140%",
    height: "160%",
  });
  filter.append(
    svgEl("feDropShadow", {
      dx: 0,
      dy: 1,
      stdDeviation: 1.5,
      "flood-color": "#364c62",
      "flood-opacity": 0.23,
    }),
  );
  defs.append(filter);
  const land = svgEl("g"),
    markers = svgEl("g");
  for (const p of geometry) {
    const r = records.get(p.name);
    land.append(
      svgEl("path", {
        d: p.d,
        fill: r ? "#e1e8ee" : "#e8edf1",
        stroke: "#9baeba",
        "stroke-width": 0.9,
        "fill-rule": "evenodd",
      }),
    );
  }
  const points = geometry
    .filter((p) => records.get(p.name))
    .map((p) => ({ ...p, r: records.get(p.name) }))
    .sort(
      (a, b) =>
        Number(a.r.stale || a.r.inceleme_bayragi) -
        Number(b.r.stale || b.r.inceleme_bayragi),
    );
  for (const p of layoutMarkers(points)) {
    const [cx, cy] = p.center;
    const stale = !online || p.r.stale || p.r.inceleme_bayragi;
    const g = svgEl("g", {
      opacity: stale ? 0.72 : 1,
      "aria-label": `${p.name}: ${p.r.durum ?? "Bilinmiyor"}, ${temperature(p.r.sicaklik)}, ${recordStatus(p.r, online)}`,
    });
    g.append(
      svgEl("circle", {
        cx,
        cy,
        r: p.compact ? 3 : 4,
        fill: stale ? "#a47831" : "#152b45",
        stroke: "#fff",
        "stroke-width": 1,
      }),
    );
    if (p.compact) {
      g.append(weatherGlyph(weatherIcon(p.r.durum), cx - 9, cy - 17, 18));
    } else {
      const ax = Math.max(p.x, Math.min(p.x + p.w, cx)),
        ay = Math.max(p.y, Math.min(p.y + p.h, cy));
      g.append(
        svgEl("line", {
          x1: cx,
          y1: cy,
          x2: ax,
          y2: ay,
          stroke: "#7890a4",
          "stroke-width": 1,
        }),
        svgEl("rect", {
          x: p.x,
          y: p.y,
          width: p.w,
          height: p.h,
          rx: 6,
          fill: "#f9fbfd",
          stroke: stale ? "#ba9a60" : "#a5b8c7",
          filter: "url(#label-shadow)",
        }),
      );
      g.append(
        weatherGlyph(
          weatherIcon(p.r.durum),
          p.x + 5,
          p.y + (p.h - (p.dense ? 20 : 32)) / 2,
          p.dense ? 20 : 32,
        ),
      );
      const tx = p.x + (p.dense ? 27 : 43),
        name = p.name + (stale ? " *" : "");
      g.append(
        svgEl(
          "text",
          {
            x: tx,
            y: p.y + (p.dense ? 11 : 18),
            "font-size": Math.min(
              p.dense ? 9 : 14,
              (p.w - (p.dense ? 27 : 43) - 4) /
                (Math.max(1, name.length) * 0.56),
            ),
            "font-weight": 700,
            fill: "#162337",
          },
          name,
        ),
        svgEl(
          "text",
          {
            x: tx,
            y: p.y + (p.dense ? 23 : 36),
            "font-size": p.dense ? 11 : 16,
            "font-weight": 700,
            fill: "#162337",
          },
          temperature(p.r.sicaklik),
        ),
      );
    }
    markers.append(g);
  }
  svg.replaceChildren(defs, land, markers);
}
export function drawKioskChart(svg, rows, metric) {
  const data = chartSeries(rows, metric),
    valid = data.filter((p) => p.v !== null);
  svg.replaceChildren();
  const color = metric === "snr_raw" ? "#249346" : "#2878c7";
  const X = 48,
    Y = 14,
    W = 475,
    H = 166;
  let lo = valid.length ? Math.min(...valid.map((p) => p.v)) : 0,
    hi = valid.length ? Math.max(...valid.map((p) => p.v)) : 40;
  if (metric === "snr_raw") {
    lo = Math.min(lo, 15);
    hi = Math.max(hi, 20);
  }
  if (lo === hi) {
    lo--;
    hi++;
  }
  const pad = (hi - lo) * 0.08;
  lo -= pad;
  hi += pad;
  const raw = (hi - lo) / 5,
    base = 10 ** Math.floor(Math.log10(raw));
  const step = ([1, 2, 2.5, 5, 10].find((n) => n * base >= raw) ?? 10) * base;
  lo = Math.floor(lo / step) * step;
  hi = Math.ceil(hi / step) * step;
  const start = data[0]?.t ?? 0,
    end = Math.max(start + 1000, data.at(-1)?.t ?? start);
  const x = (t) => X + ((t - start) / (end - start)) * W,
    y = (v) => Y + H - ((v - lo) / (hi - lo)) * H;
  svg.append(
    svgEl("rect", { x: X, y: Y, width: W, height: H, fill: "#f5f8fc" }),
  );
  for (let n = lo; n <= hi + step / 100; n += step) {
    svg.append(
      svgEl("line", {
        x1: X,
        x2: X + W,
        y1: y(n),
        y2: y(n),
        stroke: "#d1dbe5",
        "stroke-width": 0.8,
      }),
      svgEl(
        "text",
        {
          x: X - 7,
          y: y(n) + 4,
          "font-size": 12,
          "text-anchor": "end",
          fill: "#31465e",
        },
        Number(n.toFixed(4)),
      ),
    );
  }
  for (let i = 0; i <= 4; i++) {
    const xx = X + (i * W) / 4;
    svg.append(
      svgEl("line", {
        x1: xx,
        x2: xx,
        y1: Y,
        y2: Y + H,
        stroke: "#dbe3ec",
        "stroke-width": 0.8,
      }),
    );
    if (valid.length) {
      const t = start + ((end - start) * i) / 4;
      svg.append(
        svgEl(
          "text",
          {
            x: xx,
            y: Y + H + 18,
            "font-size": 11,
            "text-anchor": i === 0 ? "start" : i === 4 ? "end" : "middle",
            fill: "#31465e",
          },
          new Date(t).toLocaleTimeString("tr-TR", {
            timeZone: "Europe/Istanbul",
          }),
        ),
      );
    }
  }
  svg.append(
    svgEl("path", {
      d: `M${X} ${Y}V${Y + H}H${X + W}`,
      fill: "none",
      stroke: "#71849a",
      "stroke-width": 1,
    }),
  );
  if (metric === "snr_raw")
    for (const n of [15, 20])
      svg.append(
        svgEl("line", {
          x1: X,
          x2: X + W,
          y1: y(n),
          y2: y(n),
          stroke: "#8c9aaa",
          "stroke-dasharray": "5 4",
        }),
      );
  for (const run of segments(data)) {
    const pts = run.map((p) => `${x(p.t)},${y(p.v)}`);
    if (run.length > 1) {
      svg.append(
        svgEl("polygon", {
          points: `${x(run[0].t)},${Y + H} ${pts.join(" ")} ${x(run.at(-1).t)},${Y + H}`,
          fill: color,
          "fill-opacity": 0.1,
        }),
        svgEl("polyline", {
          points: pts.join(" "),
          stroke: color,
          "stroke-width": 1.9,
          fill: "none",
          "stroke-linejoin": "round",
        }),
      );
    } else
      svg.append(
        svgEl("circle", {
          cx: x(run[0].t),
          cy: y(run[0].v),
          r: 3,
          fill: color,
        }),
      );
  }
  if (!valid.length)
    svg.append(
      svgEl(
        "text",
        {
          x: X + W / 2,
          y: Y + H / 2,
          "text-anchor": "middle",
          "font-size": 15,
          fill: "#60758a",
        },
        "Geçerli ölçüm bekleniyor",
      ),
    );
  svg.append(
    svgEl(
      "text",
      {
        x: 13,
        y: Y + H / 2,
        transform: `rotate(-90 13 ${Y + H / 2})`,
        "text-anchor": "middle",
        "font-size": 12,
        fill: "#31465e",
      },
      metric === "snr_raw" ? "SNR (ham)" : "RSSI (ham)",
    ),
  );
}
