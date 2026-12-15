"""PHONE-AS-CLIENT SERVER — Kevin's phone as a thin voice client.

Design: the brain lives in one place (this process, on Kevin's
machine); the phone is just ears + mouth + the core state display. This module is the
v1 skeleton with a *working local text endpoint*:

    POST /say    {"text": "..."}     -> {"reply": "...", ...}
    GET  /health                     -> {"ok": true, ...}
    GET  /gate                       -> pending approval queue
    GET  /                           -> the command-center UI
                                        (presence-web, bundled with the
                                        app; its panels read the local
                                        API below — real state or an
                                        honest empty state, no demo data)
    GET  /panel/<name>               -> command-center panel (feed|
                                        ideas|goals|artifacts|godseye|
                                        wallet|systems), real local
                                        state or an honest empty state
                                        (jarvis/panels.py)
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
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .brain import Brain
from .gate import Gate, GateError
from .panels import PANELS, EventLog, build_panel

PAIRING_HEADER = "X-Jarvis-Pairing-Token"


def presence_web_dir() -> Path:
    """Where the command-center UI (presence-web/) lives.

    Source checkout: the repo root's ``presence-web`` folder. Frozen
    exe: PyInstaller's data root (``sys._MEIPASS`` — the spec bundles
    presence-web there), because the exe's own folder holds models/
    and state/, not the app's bundled files.
    """
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS")) / "presence-web"
    return Path(__file__).resolve().parents[1] / "presence-web"


def _summarise(text: str, limit: int = 120) -> str:
    """One-line, length-bounded form of a command/reply for the feed."""
    flat = " ".join(str(text).split())
    return flat if len(flat) <= limit else flat[:limit - 1] + "…"


def make_handler(brain: Brain, gate: Gate, pairing_token: str = "",
                 binder=None, config=None, events: EventLog | None = None):
    if events is None:
        events = EventLog()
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

        def _send_html(self, body: bytes):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_js(self, body: bytes):
            self.send_response(200)
            self.send_header("Content-Type",
                             "text/javascript; charset=utf-8")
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
            elif self.path in ("/", "/index.html"):
                # The command-center UI. It is a shell: every panel
                # in it reads /panel/<name> from THIS server, so what
                # it shows is this process's real state or an honest
                # empty state — the page itself carries no data.
                page = presence_web_dir() / "index.html"
                if page.exists():
                    self._send_html(page.read_bytes())
                else:
                    self._send(404, {"error": "command-center UI not "
                                              f"found at {page}"})
            elif self.path.split("?")[0] == "/vendor/anime.min.js":
                # The UI's one vendored asset: anime.js v3.2.2 (MIT,
                # presence-web/vendor/), driving the tab/panel springs.
                # Whitelisted by exact path — this is not a static
                # file server, and nothing else under presence-web/
                # is reachable over HTTP.
                asset = presence_web_dir() / "vendor" / "anime.min.js"
                if asset.exists():
                    self._send_js(asset.read_bytes())
                else:
                    self._send(404, {"error": "vendored asset not "
                                              f"found at {asset}"})
            elif self.path.startswith("/panel/"):
                name = self.path[len("/panel/"):].split("?")[0]
                if name in PANELS:
                    self._send(200, build_panel(
                        name, brain=brain, gate=gate, events=events,
                        config=config))
                else:
                    self._send(404, {"error": "unknown panel",
                                     "panels": list(PANELS)})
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
                    heard = str(data.get("text", ""))
                    reply = brain.handle(heard)
                    events.record("command",
                                  f"Command: {_summarise(heard)}")
                    events.record("reply",
                                  f"Jarvis: {_summarise(reply.speech)}")
                    if reply.gate_action_id:
                        events.record(
                            "gate",
                            f"Queued at the gate: {reply.gate_action_id}")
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
                    heard = str(data.get("text", ""))
                    result = binder.handle(heard)
                    events.record("command",
                                  f"Voice: {_summarise(heard)}")
                    events.record("reply",
                                  f"Jarvis: {_summarise(result.speech)}")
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
                            events.record(
                                "gate",
                                f"Approved + dispatched via bridge: "
                                f"{action_id}")
                            self._send(200, {"dispatched": action_id,
                                             "bridge": response})
                        else:
                            entry = gate.execute(action_id)
                            events.record(
                                "gate",
                                f"Approved + executed: {entry['title']}")
                            self._send(200, {"executed": entry["action_id"],
                                             "title": entry["title"]})
                    else:
                        action = gate.reject(action_id)
                        events.record(
                            "gate",
                            f"Rejected at the gate: {action['title']}")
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
          pairing_token: str = "", binder=None,
          config=None) -> ThreadingHTTPServer:
    if not pairing_token and not is_loopback(host):
        raise ValueError(
            f"Refusing to start: binding the phone-client server to "
            f"{host!r} (beyond loopback) with an EMPTY pairing token "
            f"would let anyone on the network drive the brain and the "
            f"approval gate. Set server_pairing_token in the config "
            f"first, or bind 127.0.0.1 for local-only use.")
    events = EventLog()
    server = ThreadingHTTPServer((host, port),
                                 make_handler(brain, gate, pairing_token,
                                              binder=binder, config=config,
                                              events=events))
    server.jarvis_events = events  # hosts/tests can read the feed log
    return server
