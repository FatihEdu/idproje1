import { initialState, applySummary, applyRadio } from "./store.js";
export class Session {
  constructor(
    api,
    onChange,
    { WebSocketImpl = globalThis.WebSocket, pollMs = 5000 } = {},
  ) {
    this.api = api;
    this.onChange = onChange;
    this.WS = WebSocketImpl;
    this.pollMs = pollMs;
    this.state = initialState();
    this.generation = 0;
    this.liveRevision = 0;
  }
  emit(patch = {}) {
    this.state = { ...this.state, ...patch };
    this.onChange(this.state);
  }
  start() {
    this.stop();
    this.state = initialState();
    this.liveRevision = 0;
    this.active = true;
    this.abort = new AbortController();
    this.retry = 0;
    this.emit();
    this.refresh();
    this.connect();
    this.poll = setInterval(() => this.refresh(), this.pollMs);
  }
  stop() {
    this.active = false;
    this.generation++;
    this.abort?.abort();
    clearInterval(this.poll);
    clearInterval(this.ping);
    clearTimeout(this.reconnect);
    clearTimeout(this.handshake);
    if (this.socket) {
      this.socket.onclose = null;
      this.socket.onmessage = null;
      this.socket.onopen = null;
      this.socket.onerror = null;
      this.socket.close();
    }
    this.socket = null;
    this.inflight = null;
    this.pending = false;
  }
  async refresh() {
    if (!this.active) return;
    if (this.inflight) {
      this.pending = true;
      return this.inflight;
    }
    const generation = this.generation;
    const revision = this.liveRevision;
    const run = async () => {
      try {
        const data = await this.api.summary(this.abort.signal);
        if (this.active && generation === this.generation) {
          this.state = applySummary(this.state, data, {
            preserveLive: revision !== this.liveRevision,
          });
          this.emit();
        }
      } catch (e) {
        if (this.active && generation === this.generation)
          this.emit({ rest: "error", error: e.message });
      } finally {
        if (generation === this.generation) {
          this.inflight = null;
          if (this.pending) {
            this.pending = false;
            this.refresh();
          }
        }
      }
    };
    this.inflight = run();
    return this.inflight;
  }
  connect() {
    if (!this.active) return;
    const generation = this.generation;
    this.emit({ connection: "connecting" });
    let ws;
    try {
      ws = new this.WS(this.api.wsUrl());
    } catch (e) {
      this.scheduleRetry(generation);
      return;
    }
    this.socket = ws;
    const current = () =>
      this.active && generation === this.generation && this.socket === ws;
    this.handshake = setTimeout(() => {
      if (current() && ws.readyState === 0) ws.close();
    }, 8000);
    ws.onopen = () => {
      if (!current()) return;
      clearTimeout(this.handshake);
      this.lastHeartbeat = Date.now();
      this.emit({ connection: "open", lastPong: null });
      ws.send("ping");
      this.ping = setInterval(() => {
        if (!current() || ws.readyState !== 1) return;
        if (Date.now() - this.lastHeartbeat > 45000) {
          ws.close();
          return;
        }
        ws.send("ping");
      }, 15000);
    };
    ws.onmessage = (e) => {
      if (!current()) return;
      try {
        const event = JSON.parse(e.data);
        if (!event || typeof event.type !== "string")
          throw new Error("Geçersiz WebSocket olayı.");
        if (event.type === "pong") {
          this.lastHeartbeat = Date.now();
          this.emit({ lastPong: Date.now() });
          return;
        }
        if (event.type === "snapshot") {
          this.retry = 0;
          this.liveRevision++;
          const rest = this.state.rest,
            error = this.state.error;
          this.state = { ...applySummary(this.state, event.data), rest, error };
          this.refresh();
        } else if (event.type === "radio_telemetry") {
          this.liveRevision++;
          this.state = applyRadio(this.state, event.data);
        } else if (event.type === "weather_bulletin") {
          this.refresh();
        } else {
          return;
        }
        this.emit({
          lastEvent: Date.now(),
          receivedEvents: this.state.receivedEvents + 1,
          protocolError: null,
        });
      } catch (err) {
        this.emit({ protocolError: err.message });
      }
    };
    ws.onerror = () => {
      if (current()) this.emit({ connection: "error" });
    };
    ws.onclose = () => {
      if (!current()) return;
      clearTimeout(this.handshake);
      clearInterval(this.ping);
      this.emit({ connection: "reconnecting" });
      this.scheduleRetry(generation);
    };
  }
  scheduleRetry(generation) {
    if (!this.active || generation !== this.generation) return;
    this.emit({ connection: "reconnecting" });
    const delay = Math.min(30000, 1000 * 2 ** Math.min(this.retry++, 5));
    this.reconnect = setTimeout(() => this.connect(), delay);
  }
}
