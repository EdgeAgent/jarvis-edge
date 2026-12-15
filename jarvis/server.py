"""PHONE-AS-CLIENT SERVER — Kevin's phone as a thin voice client.

Design: the brain lives in one place (this process, on Kevin's
machine); the phone is just ears + mouth + the core state display. This module is the
v1 skeleton with a *working local text endpoint*:

    POST /say    {"text": "..."}     -> {"reply": "...", ...}
    GET  /health                     -> {"ok": true, ...}
    GET  /gate                       -> pending approval queue
    GET  /hud/<slice>                -> HUD feed (system|brain|pipelines|
                                        connections|agents), real or NO FEED
    POST /gate/approve {"id": "..."} -> approve + execute (Kevin's tap)
    POST /gate/reject  {"id": "..."} -> reject
    POST /voice  {"text": "..."}     -> the voice binding (jarvis/voice.py):
                                        fast-path HUD commands, status
                                        reads, and gated work routed
                                        bridge + THIS process's gate.
                                        Present only when serve() is
                                        given a binder; /gate/approve
                                        then dispatches binder-registered
                                        actions through the bridge instead
                                        of executing them directly.

Voice streaming from the phone is roadmap (see README) — the endpoint
contract is the same brain either way, so a streaming client drops in
without a brain change. Stdlib only.

AUTH (panel fix A9, 2026-12-01; fail-closed, Round 2 2026-12-01):
the default bind is loopback, which only this machine can reach.
Binding beyond loopback (the only way a phone can reach it) REQUIRES
a pairing token (``JarvisConfig.server_pairing_token``): every
request must then carry it in the ``X-Jarvis-Pairing-Token`` header
or it gets a 401. A non-loopback bind with an EMPTY token is refused
at startup — :func:`serve` raises and the server never starts; the
check lives in ``serve()`` itself so every caller (CLI, launcher)
inherits it. Loopback with no token stays allowed (local dev).
Same paired-device idea as the Brain Bridge: one shared secret,
checked on every request, no sessions.
"""

from __future__ import annotations

import hmac
import ipaddress
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .brain import Brain
from .gate import Gate, GateError

PAIRING_HEADER = "X-Jarvis-Pairing-Token"


def make_handler(brain: Brain, gate: Gate, pairing_token: str = "",
                 binder=None):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):  # keep the console clean
            pass

        def _authorised(self) -> bool:
            if not pairing_token:
                return True
            sent = self.headers.get(PAIRING_HEADER) or ""
            return hmac.compare_digest(sent, pairing_token)

        def _send(self, code: int, obj: dict):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if not length:
                return {}
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def do_GET(self):
            if not self._authorised():
                self._send(401, {"error": "pairing token required"})
            elif self.path == "/health":
                self._send(200, {"ok": True, "service": "jarvis",
                                 "pending_gate": len(gate.pending())})
            elif self.path == "/gate":
                self._send(200, {"pending": gate.pending()})
            elif self.path.startswith("/hud/"):
                # HUD feed transport (spec: BRIDGE / FEED TRANSPORT):
                # one endpoint per v1 slice, each response carrying
                # its own last_updated stamp. Pairing applies here
                # exactly as everywhere else (checked above).
                from .feeds import SLICES, one_feed
                name = self.path[len("/hud/"):].split("?")[0]
                if name in SLICES:
                    self._send(200, one_feed(name))
                else:
                    self._send(404, {"error": "unknown hud slice",
                                     "slices": list(SLICES)})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            if not self._authorised():
                self._send(401, {"error": "pairing token required"})
                return
            try:
                data = self._body()
                if self.path == "/say":
                    reply = brain.handle(str(data.get("text", "")))
                    self._send(200, {
                        "reply": reply.speech,
                        "awaiting_confirmation": reply.awaiting_confirmation,
                        "gate_action_id": reply.gate_action_id,
                        "panel": ({"kind": reply.panel.kind,
                                   "title": reply.panel.title}
                                  if reply.panel else None),
                    })
                elif self.path == "/voice":
                    if binder is None:
                        self._send(404, {"error": "no voice binder "
                                                "wired in this process"})
                        return
                    result = binder.handle(str(data.get("text", "")))
                    self._send(200, {
                        "reply": result.speech,
                        "route": result.route,
                        "hud_commands": result.hud_commands,
                        "gate_action_id": result.gate_action_id,
                        "awaiting_confirmation":
                            result.awaiting_confirmation,
                        "elapsed_ms": result.elapsed_ms,
                        "control": result.control,
                    })
                elif self.path in ("/gate/approve", "/gate/reject"):
                    action_id = str(data.get("id", ""))
                    if self.path == "/gate/approve":
                        gate.approve(action_id)
                        if binder is not None and binder.handles(action_id):
                            # A voice order (panel R2 wiring): the
                            # approval is consumed by the BRIDGE via
                            # gate.execute() — exactly once — not by
                            # a direct execute here.
                            response = binder.dispatch_approved(action_id)
                            self._send(200, {"dispatched": action_id,
                                             "bridge": response})
                        else:
                            entry = gate.execute(action_id)
                            self._send(200, {"executed": entry["action_id"],
                                             "title": entry["title"]})
                    else:
                        action = gate.reject(action_id)
                        self._send(200, {"rejected": action["id"]})
                else:
                    self._send(404, {"error": "not found"})
            except GateError as exc:
                self._send(409, {"error": str(exc)})
            except Exception as exc:  # never hang a phone client
                self._send(500, {"error": str(exc)})

    return Handler


def is_loopback(host: str) -> bool:
    """True when `host` only accepts connections from this machine."""
    if host in ("localhost",):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def serve(brain: Brain, gate: Gate, host: str, port: int,
          pairing_token: str = "", binder=None) -> ThreadingHTTPServer:
    if not pairing_token and not is_loopback(host):
        raise ValueError(
            f"Refusing to start: binding the phone-client server to "
            f"{host!r} (beyond loopback) with an EMPTY pairing token "
            f"would let anyone on the network drive the brain and the "
            f"approval gate. Set server_pairing_token in the config "
            f"first, or bind 127.0.0.1 for local-only use.")
    server = ThreadingHTTPServer((host, port),
                                 make_handler(brain, gate, pairing_token,
                                              binder=binder))
    return server
