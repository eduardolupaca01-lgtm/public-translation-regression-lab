"""Authenticated loopback bridge for cache-first lookup and local runtime queueing."""
from __future__ import annotations

import hmac
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .preparation import BackgroundWorker
from .presentation import valid_translation


class BoundedThreadingHTTPServer(ThreadingHTTPServer):
    def __init__(self, server_address, handler_class, max_workers=16):
        self._slots = threading.BoundedSemaphore(max_workers)
        super().__init__(server_address, handler_class)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


class PreparedService:
    def __init__(self, session, *, host="127.0.0.1", port=0, start_worker=True, diagnostics_provider=None):
        if host != "127.0.0.1":
            raise ValueError("UNITY_E1_LOOPBACK_ONLY")
        self.session = session
        self.host = host
        self.requested_port = port
        self.token = secrets.token_hex(32)
        self.server = None
        self.http_thread = None
        self.worker = BackgroundWorker(session) if start_worker else None
        self.diagnostics_provider = diagnostics_provider

    def _authorized(self, handler):
        if handler.headers.get("Origin") is not None:
            return False
        provided = handler.headers.get("X-IA-Token", "")
        return hmac.compare_digest(provided.encode("utf-8"), self.token.encode("ascii"))

    def start(self):
        if self.server is not None:
            raise RuntimeError("UNITY_E1_SERVICE_ALREADY_STARTED")
        service = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def setup(self):
                super().setup()
                self.connection.settimeout(3.0)
            def log_message(self, *_args):
                pass
            def _send(self, status, value):
                raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            def do_GET(self):
                if not service._authorized(self):
                    return self._send(403, {"error": "forbidden"})
                if self.path == "/v1/status":
                    return self._send(200, service.session.progress())
                if self.path in {"/v1/diagnostics", "/v1/compatibility"}:
                    if service.diagnostics_provider is None:
                        return self._send(501, {
                            "schema": "unity-e1-session-diagnostics-v1",
                            "status": "diagnostics-unavailable",
                            "code": "UNITY_E1_DIAGNOSTICS_PROVIDER_NOT_CONFIGURED",
                        })
                    try:
                        value = service.diagnostics_provider()
                        if self.path == "/v1/compatibility":
                            value = value.get("compatibility", {})
                        return self._send(200, value)
                    except Exception:
                        return self._send(503, {
                            "schema": "unity-e1-session-diagnostics-v1",
                            "status": "diagnostics-unavailable",
                            "code": "UNITY_E1_DIAGNOSTICS_UNAVAILABLE",
                        })
                return self._send(404, {"error": "route"})
            def do_POST(self):
                if not service._authorized(self):
                    return self._send(403, {"error": "forbidden"})
                if self.path != "/v1/prepared-lookup":
                    return self._send(404, {"error": "route"})
                if self.headers.get("Transfer-Encoding") is not None:
                    return self._send(400, {"error": "request"})
                if not self.headers.get("Content-Type", "").lower().startswith("application/json"):
                    return self._send(415, {"error": "content-type"})
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= 65536:
                        raise ValueError("size")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("size")
                    body = json.loads(raw.decode("utf-8", "strict"))
                    if not isinstance(body, dict) or set(body) != {"language", "source"}:
                        raise ValueError("shape")
                    language, source = body["language"], body["source"]
                    if language not in {"en", "ja"} or not isinstance(source, str) or not source or len(source) > 100000:
                        raise ValueError("input")
                    translated = service.session.store.lookup_prepared_text(
                        service.session.game_id, service.session.plan_id,
                        service.session.model_id, language, source
                    )
                    if translated is not None and valid_translation(source, translated):
                        return self._send(200, {"found": True, "translated": translated})
                    # A cache miss is not discarded: enqueue it idempotently for the
                    # same local OPUS worker. Unity's presenter polls this endpoint
                    # with bounded backoff and updates the same UI object when ready.
                    queued = service.session.enqueue_runtime_text(language, source)
                    if queued.get("state") == "queue-full":
                        return self._send(429, {"found": False, "translated": None})
                    return self._send(200, {"found": False, "translated": None})
                except (ValueError, TypeError, UnicodeError):
                    return self._send(400, {"error": "invalid-request"})
                except Exception:
                    return self._send(503, {"error": "runtime-queue-unavailable"})

        self.server = BoundedThreadingHTTPServer((self.host, self.requested_port), Handler, max_workers=16)
        self.server.daemon_threads = True
        if self.worker is not None:
            self.worker.start()
        self.http_thread = threading.Thread(target=self.server.serve_forever, name="unity-e1-prepared-service", daemon=True)
        self.http_thread.start()
        return self.server.server_port

    def close(self, timeout=10.0):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.http_thread.join(timeout)
            self.server = None
        worker_stopped = True if self.worker is None else self.worker.stop(timeout)
        return worker_stopped and (self.http_thread is None or not self.http_thread.is_alive())
