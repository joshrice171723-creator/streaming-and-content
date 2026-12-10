"""Serve V06 tongue motion and the opt-in camera preview over loopback."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from json import dumps
from math import isfinite
from secrets import compare_digest
import socket
from threading import Lock, Thread
from time import monotonic


_ORIGINS = frozenset(('http://127.0.0.1:17862', 'http://127.0.0.1:17849'))
_FRESH_SECONDS = .185
_PREVIEW_LEASE_SECONDS = .6
_PREVIEW_FRESH_SECONDS = .35
_PREVIEW_FRAME_INTERVAL = .125


class _TongueHandler(BaseHTTPRequestHandler):
    timeout = 1.0

    def do_GET(self):
        origin = self.headers.get('Origin')
        allowed_host = f'127.0.0.1:{self.server.server_port}'
        content_type = 'application/json'
        if self.headers.get('Host') != allowed_host or (origin is not None and origin not in _ORIGINS):
            status, body = 403, b'{}'
        elif self.path == '/tongue':
            status = 200
            body = dumps(self.server.read_tongue(), allow_nan=False, separators=(',', ':')).encode('ascii')
        elif self.path == '/preview.jpg':
            status, body = self.server.read_preview(self.headers.get('X-Raccoon-Preview-Key', ''))
            if status == 200:
                content_type = 'image/jpeg'
        else:
            status, body = 404, b'{}'
        self.send_response(status)
        if status != 204:
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Vary', 'Origin')
        if origin in _ORIGINS:
            self.send_header('Access-Control-Allow-Origin', origin)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def log_message(self, format, *args):
        pass


class _TongueServer(ThreadingHTTPServer):
    allow_reuse_address = not hasattr(socket, 'SO_EXCLUSIVEADDRUSE')

    def server_bind(self):
        if not self.allow_reuse_address:
            # Windows SO_REUSEADDR can claim a port that already has a listener.
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class TongueSignal:
    def __init__(self, port=17871, preview_key=None):
        self._sample = None
        self._preview_key = (preview_key or '').encode('utf-8')
        self._preview_lock = Lock()
        self._preview_start = self._preview_until = self._preview_next_frame = 0.0
        self._preview_frame = None
        self._server = _TongueServer(('127.0.0.1', port), _TongueHandler)
        self._server.read_tongue = self._read
        self._server.read_preview = self._read_preview
        self.port = self._server.server_port
        self._worker = Thread(target=self._server.serve_forever, args=(.05,), daemon=True)
        try:
            self._worker.start()
        except RuntimeError:
            self._server.server_close()
            raise

    def _read(self):
        sample = self._sample
        if sample is None or monotonic() - sample[0] >= _FRESH_SECONDS:
            return {'amount': 0.0, 'confidence': 0.0, 'side': 0.0}
        return {'amount': sample[1], 'confidence': sample[2], 'side': sample[3]}

    def publish(self, amount, confidence, side=0.0):
        amount = self._bounded(amount)
        side = self._bounded(side, -1.0) if amount > 0.0 else 0.0
        self._sample = (monotonic(), amount, self._bounded(confidence), side)

    def _read_preview(self, key):
        with self._preview_lock:
            if not self._preview_key or not compare_digest(key.encode('utf-8'), self._preview_key):
                return 403, b'{}'
            now = monotonic()
            if now >= self._preview_until:
                self._preview_start = now
                self._preview_frame = None
            self._preview_until = now + _PREVIEW_LEASE_SECONDS
            frame = self._preview_frame
            if frame is None or now - frame[0] >= _PREVIEW_FRESH_SECONDS:
                self._preview_frame = None
                return 204, b''
            return 200, frame[1]

    def publish_preview(self, encode):
        with self._preview_lock:
            captured = monotonic()
            if captured >= self._preview_until:
                self._preview_frame = None
                return
            if captured < self._preview_next_frame:
                return
            self._preview_next_frame = captured + _PREVIEW_FRAME_INTERVAL

        jpeg = encode()
        if not jpeg:
            return
        with self._preview_lock:
            now = monotonic()
            if (self._preview_start <= captured and now < self._preview_until
                    and now - captured < _PREVIEW_FRESH_SECONDS):
                self._preview_frame = (captured, jpeg)

    @staticmethod
    def _bounded(value, lower=0.0):
        return max(lower, min(1.0, float(value))) if isfinite(value) else 0.0

    def reset(self):
        self._sample = None

    def close(self):
        self.reset()
        with self._preview_lock:
            self._preview_key = b''
            self._preview_until = 0.0
            self._preview_frame = None
        self._server.shutdown()
        self._server.server_close()
        self._worker.join()
