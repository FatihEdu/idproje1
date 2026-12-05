export function backendOrigin(value) {
  const url = new URL(value.trim());
  if (
    !["http:", "https:"].includes(url.protocol) ||
    url.username ||
    url.password ||
    url.pathname !== "/" ||
    url.search ||
    url.hash
  )
    throw new Error(
      "Backend adresi yalnızca http(s)://sunucu:port biçiminde olmalı.",
    );
  return url.origin;
}
export class Api {
  constructor(origin, fetcher = globalThis.fetch) {
    this.origin = backendOrigin(origin);
    this.fetcher = fetcher.bind(globalThis);
  }
  async get(path, params = {}, signal) {
    const url = new URL(path, this.origin);
    for (const [key, val] of Object.entries(params))
      if (val != null) url.searchParams.set(key, val);
    const controller = new AbortController();
    const abort = () => controller.abort();
    if (signal?.aborted) abort();
    else signal?.addEventListener("abort", abort, { once: true });
    const timer = setTimeout(abort, 8000);
    try {
      const response = await this.fetcher(url, {
        cache: "no-store",
        signal: controller.signal,
      });
      if (!response.ok) {
        const error = new Error(`HTTP ${response.status} — ${url.pathname}`);
        error.status = response.status;
        throw error;
      }
      return await response.json();
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener("abort", abort);
    }
  }
  summary(signal) {
    return this.get("/api/dashboard/summary", { history_limit: 120 }, signal);
  }
  latestWeather(signal) {
    return this.get("/api/weather/latest", {}, signal);
  }
  cities(signal) {
    return this.get("/api/weather/cities", {}, signal);
  }
  city(name, signal) {
    return this.get(
      `/api/weather/cities/${encodeURIComponent(name)}`,
      { limit: 25 },
      signal,
    );
  }
  bulletins(params = {}, signal) {
    return this.get(
      "/api/weather/bulletins",
      { limit: 20, offset: 0, ...params },
      signal,
    );
  }
  bulletin(id, signal) {
    return this.get(
      `/api/weather/bulletins/${encodeURIComponent(id)}`,
      {},
      signal,
    );
  }
  latestTelemetry(signal) {
    return this.get("/api/telemetry/latest", {}, signal);
  }
  history(params = {}, signal) {
    return this.get(
      "/api/telemetry/history",
      { limit: 120, order: "asc", ...params },
      signal,
    );
  }
  health(signal) {
    return this.get("/api/health", {}, signal);
  }
  wsUrl() {
    const url = new URL("/ws/dashboard", this.origin);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    return url.href;
  }
}
