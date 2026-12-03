import json
import threading
from unittest.mock import Mock, patch

import pytest
from websockets.sync.server import serve
from services.telemetry_ws import WebSocketPublisher
from services.telemetry import run_telemetry


def test_websocket_real_two_messages_same_connection():
    received = []
    connections = []
    done = threading.Event()

    def handler(ws):
        connections.append(ws)
        try:
            received.extend(json.loads(ws.recv(timeout=3)) for _ in range(2))
        finally:
            done.set()

    with serve(handler, '127.0.0.1', 0, close_timeout=1) as server:
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        pub = WebSocketPublisher(f'ws://127.0.0.1:{server.socket.getsockname()[1]}/telemetry')
        try:
            assert pub.send({'sample_id': 'a'})
            assert pub.send({'sample_id': 'b'})
            assert done.wait(4)
            assert received == [{'sample_id': 'a'}, {'sample_id': 'b'}]
            assert len(connections) == 1
        finally:
            pub.close()
            server.shutdown()
            worker.join(timeout=4)


def test_reconnect_and_backoff():
    first, second = Mock(), Mock()
    first.recv.side_effect = TimeoutError
    second.recv.side_effect = TimeoutError
    first.send.side_effect = OSError('offline')
    pub = WebSocketPublisher('ws://localhost:8000/telemetry')
    with patch('services.telemetry_ws.connect', side_effect=[first, second]) as dial, \
         patch('services.telemetry_ws.time.monotonic', return_value=100) as clock:
        with pytest.raises(OSError):
            pub.send({'sample_id': 'lost'})
        first.close.assert_called_once()
        assert not pub.send({'sample_id': 'skip'})
        assert dial.call_count == 1
        clock.return_value = 103
        assert pub.send({'sample_id': 'latest'})
        assert dial.call_count == 2
        assert json.loads(second.send.call_args.args[0]) == {'sample_id': 'latest'}
        pub.close()
        second.close.assert_called_once()


def test_repeated_connect_failure_caps_backoff():
    pub = WebSocketPublisher('ws://localhost:8000/telemetry')
    with patch('services.telemetry_ws.connect', side_effect=OSError), \
         patch('services.telemetry_ws.time.monotonic', return_value=100) as clock:
        for _ in range(8):
            with pytest.raises(OSError):
                pub.send({})
            clock.return_value = pub.retry_at
        assert pub.delay == 30
        assert pub.connection is None


@pytest.mark.parametrize('url', ['http://localhost', 'ws:///missing'])
def test_invalid_url(url):
    with pytest.raises(ValueError):
        WebSocketPublisher(url)


def test_telemetry_loop_uses_websocket_and_closes(tmp_path):
    stop = threading.Event()
    with patch('services.telemetry.collect', return_value={'sample_id':'a'}), \
         patch('services.telemetry.WebSocketPublisher') as cls, \
         patch('services.telemetry.post_sample') as http:
        client = cls.return_value
        client.send.side_effect = lambda sample: stop.set()
        run_telemetry(Mock(), Mock(), stop, base=tmp_path, url='ws://localhost:8000/telemetry')
        client.send.assert_called_once_with({'sample_id':'a'})
        client.close.assert_called_once()
        http.assert_not_called()
        assert json.loads((tmp_path/'telemetry/latest.json').read_text()) == {'sample_id':'a'}


def test_no_endpoint_keeps_local_file(tmp_path, monkeypatch):
    monkeypatch.delenv('TELEMETRY_URL', raising=False)
    stop = threading.Event()
    def collect(*_):
        stop.set()
        return {'sample_id':'a'}
    with patch('services.telemetry.collect', side_effect=collect), \
         patch('services.telemetry.WebSocketPublisher') as cls:
        run_telemetry(Mock(), Mock(), stop, base=tmp_path)
        cls.assert_not_called()
        assert (tmp_path/'telemetry/latest.json').exists()
