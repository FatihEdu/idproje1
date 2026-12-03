"""Persistent, best-effort WebSocket transport for live telemetry."""
import json
import logging
import time
from urllib.parse import urlsplit

from websockets.sync.client import connect


class WebSocketPublisher:
    def __init__(self, url):
        parsed = urlsplit(url)
        if parsed.scheme not in ('ws', 'wss') or not parsed.hostname:
            raise ValueError('Expected a ws:// or wss:// URL')
        self.url = url
        self.connection = None
        self.retry_at = 0.0
        self.delay = 2.0

    def close(self):
        connection, self.connection = self.connection, None
        if connection is not None:
            try:
                connection.close()
            except Exception:
                logging.debug('Telemetry WebSocket close failed')

    def send(self, sample):
        """Return False during backoff. No replay or application-level ACK."""
        if time.monotonic() < self.retry_at:
            return False
        payload = json.dumps(sample, ensure_ascii=False, allow_nan=False)
        try:
            if self.connection is None:
                self.connection = connect(
                    self.url, open_timeout=3, close_timeout=1,
                    ping_interval=10, ping_timeout=5, proxy=None,
                    compression=None, max_size=65536, max_queue=16,
                )
            # Drain optional server messages; they aren't delivery acknowledgements.
            for _ in range(16):
                try:
                    self.connection.recv(timeout=0)
                except TimeoutError:
                    break
            self.connection.send(payload)
        except Exception:
            self.close()
            self.retry_at = time.monotonic() + self.delay
            self.delay = min(30.0, self.delay * 2)
            raise
        self.delay = 2.0
        self.retry_at = 0.0
        return True
