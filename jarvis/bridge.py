"""THE PIP BRIDGE — work orders, executed with verification.

Build round, 2026-12-01 (spec: BRIDGE / FEED TRANSPORT). The bridge
is a named mechanism, not a parity slogan: Jarvis plans a work order;
the host stack executes it and answers with a read-back verification.
No verification, no reported success.

Work order (request):
    {"id": ..., "capability": ..., "args": {...},
     "gate_action_id": ...}        # required for gated capabilities

Response:
    {"id": ..., "status": "done" | "failed" | "down",
     "result": ..., "verification": ...}

Rules implemented here, from the spec:
- The order ``id`` doubles as the idempotency key: a repeated id
  returns the recorded response instead of executing twice. Only
  terminal EXECUTED responses (status ``done``) are recorded — a
  ``down`` or ``failed`` attempt never burns the id, so the same
  order can be retried once an executor or an approval exists
  (panel fix round, 2026-12-01: the ledger used to record every
  response and permanently poison retries).
- A gated (state-changing) capability refuses to run without a
  ``gate_action_id`` — and refuses outright when this bridge has NO
  Gate wired in (fail-closed: the shipped CLI construction used to
  build the bridge gateless and the check silently skipped). When a
  Gate is supplied, the id must name a real action whose ``kind``
  matches the capability and whose status is exactly ``approved``;
  the approval is then CONSUMED via ``gate.execute()`` — exactly
  once, never reusable, never transferable across kinds. If the
  approved action carried its own effect, ``execute()`` ran it and
  that was the execution; the bridge never runs it a second time.
- The three local capabilities (memory-recall, memory-store,
  schedule) execute in-process. ``schedule`` books from the order's
  args (spoken-style ``text`` or structured ``title`` + ``when``)
  and verifies by reading the booking back out of the book — it
  never stamps ``done`` on an action it did not perform. The eight
  pip-bridge capabilities execute only when a host executor is
  injected (Pip's live session); with no executor they answer
  ``down`` — honestly, never faked.
- Executability is established BEFORE the approval is consumed, on
  BOTH paths (panel R1, voice-binding round 2026-12-01): a
  pip-bridge order with no host executor answers ``down`` first;
  a local order whose executor is not wired answers ``down`` first,
  and a local order that cannot run at all (e.g. a ``schedule``
  order with no bookable instruction) answers ``failed`` first.
  A no-run never spends Kevin's tap. The one exception is an
  approval carrying its OWN effect: ``gate.execute()`` running that
  effect IS the execution, so there is no separate capability run
  to pre-flight.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .capabilities import CAPABILITIES
from .gate import Gate, GateError
from .scheduler import ScheduleIntent, parse_schedule_intent

_BY_NAME = {c.name: c for c in CAPABILITIES}


class Bridge:
    def __init__(self, memory=None, schedule_book=None, gate: Gate | None = None,
                 seen_path: str | Path | None = None, pip_executor=None):
        self.memory = memory
        self.schedule_book = schedule_book
        self.gate = gate
        self.pip_executor = pip_executor
        self._seen_path = Path(seen_path) if seen_path else None
        self._seen: dict[str, dict] = {}
        if self._seen_path and self._seen_path.exists():
            loaded = json.loads(self._seen_path.read_text(encoding="utf-8"))
            # Heal ledgers written before the fix round: only executed
            # responses belong in here; anything else was a poisoned id.
            self._seen = {k: v for k, v in loaded.items()
                          if isinstance(v, dict) and v.get("status") == "done"}

    # -- idempotency ledger -------------------------------------------
    def _record(self, order_id: str, response: dict) -> None:
        self._seen[order_id] = response
        if self._seen_path:
            self._seen_path.parent.mkdir(parents=True, exist_ok=True)
            self._seen_path.write_text(json.dumps(self._seen, indent=2),
                                       encoding="utf-8")

    # -- main entry -----------------------------------------------------
    def handle(self, order: dict) -> dict:
        order_id = str(order.get("id") or "")
        if not order_id:
            return {"id": "", "status": "failed", "result": None,
                    "verification": None,
                    "error": "work order has no id (the id is the "
                             "idempotency key — it is required)"}
        if order_id in self._seen:
            replay = dict(self._seen[order_id])
            replay["duplicate"] = True
            return replay
        response = self._execute(order_id, order)
        # Idempotency covers EXECUTIONS. A down/failed response is not
        # an execution: recording it would burn the order id forever
        # (panel G3). Only terminal executed responses are ledgered.
        if response.get("status") == "done":
            self._record(order_id, response)
        return response

    def _execute(self, order_id: str, order: dict) -> dict:
        name = str(order.get("capability") or "")
        cap = _BY_NAME.get(name)
        if cap is None:
            return self._resp(order_id, "failed", None, None,
                              f"unknown capability {name!r}")
        args = order.get("args") or {}

        gate_receipt = None
        if cap.state_changing:
            gate_id = str(order.get("gate_action_id") or "")
            if not gate_id:
                return self._resp(order_id, "failed", None, None,
                                  f"capability {name!r} is gated: a "
                                  "gate_action_id is required")
            if self.gate is None:
                # Fail-closed (panel G1): a bridge built without a
                # Gate must refuse gated work, never skip the check.
                return self._resp(
                    order_id, "failed", None, None,
                    f"capability {name!r} is gated and this bridge "
                    "has no approval gate wired in — refusing")
            action = self.gate.get(gate_id)
            if action is None:
                return self._resp(order_id, "failed", None, None,
                                  f"gate action {gate_id!r} not found")
            if action.get("kind") != name:
                # An approval authorises its own kind, nothing else
                # (panel G2: one 'web' approval used to run anything).
                return self._resp(
                    order_id, "failed", None, None,
                    f"gate action {gate_id!r} is kind "
                    f"{action.get('kind')!r}, not {name!r} — an "
                    "approval never transfers across kinds")
            if action.get("status") != "approved":
                return self._resp(
                    order_id, "failed", None, None,
                    f"gate action {gate_id!r} is "
                    f"{action.get('status')}, not approved")
            if cap.executor == "pip-bridge" and self.pip_executor is None:
                # Host down: answer honestly WITHOUT consuming the
                # approval — Kevin's tap is not spent on a no-run.
                return self._resp(
                    order_id, "down", None, None,
                    f"capability {name!r} runs on Pip's host stack and "
                    "no Pip session is behind the bridge in this "
                    "process (approval left unconsumed)")
            if cap.executor == "local" and not self.gate.has_effect(gate_id):
                # Panel R1: the same ordering on the local path. When
                # the approval carries no effect of its own, THIS
                # bridge's capability run is the execution — so prove
                # it can run BEFORE gate.execute() spends the tap.
                # (An effect-carrying approval is different: running
                # the effect IS the execution; nothing to pre-flight.)
                preflight = self._preflight_local(order_id, name, args)
                if preflight is not None:
                    return preflight
            try:
                receipt = self.gate.execute(gate_id)
            except GateError as exc:
                return self._resp(order_id, "failed", None, None, str(exc))
            gate_receipt = {"gate_action_id": gate_id, "kind": name,
                            "executed_at": receipt.get("executed_at")}
            if receipt.get("effect_ran"):
                # The approved action carried its own effect and
                # execute() just ran it — that WAS the execution.
                # Running the capability again here would do it twice.
                return self._resp(order_id, "done", receipt.get("result"),
                                  {"gate": gate_receipt,
                                   "executor": "the approved gate "
                                               "action's own effect"})

        response = self._run_capability(order_id, cap, name, args)
        if gate_receipt is not None and response.get("status") == "done":
            response["verification"] = {
                "gate": gate_receipt,
                "detail": response.get("verification")}
        return response

    def _preflight_local(self, order_id: str, name: str,
                         args: dict) -> dict | None:
        """Prove a local capability can run, BEFORE its approval is
        consumed (panel R1). Returns a ``down``/``failed`` response
        when it cannot run — the approval stays ``approved`` and
        reusable — or None when the run may proceed.

        Mirrors the checks ``_run_capability`` makes, in the same
        words, minus the side effects: executor wired? instruction
        actually runnable? Nothing here books, stores or recalls.
        """
        if name == "schedule":
            if self.schedule_book is None:
                return self._resp(
                    order_id, "down", None, None,
                    f"local executor for {name!r} is not wired in "
                    "this process (approval left unconsumed)")
            if self._schedule_intent(args) is None:
                return self._resp(
                    order_id, "failed", None, None,
                    "schedule order carried no bookable instruction: "
                    "pass args.text (a spoken-style instruction) or "
                    "args.title + args.when (ISO) — nothing was booked "
                    "(approval left unconsumed)")
            return None
        if name in ("memory-recall", "memory-store"):
            if self.memory is None:
                return self._resp(
                    order_id, "down", None, None,
                    f"local executor for {name!r} is not wired in "
                    "this process (approval left unconsumed)")
            return None
        return None

    def _run_capability(self, order_id: str, cap, name: str,
                        args: dict) -> dict:
        if cap.executor == "pip-bridge":
            if self.pip_executor is None:
                return self._resp(
                    order_id, "down", None, None,
                    f"capability {name!r} runs on Pip's host stack and "
                    "no Pip session is behind the bridge in this process")
            result = self.pip_executor(name, args)
            return self._resp(order_id, "done", result,
                              {"executor": "pip-bridge (injected host "
                                             "executor)"})

        # local executors
        if name == "memory-recall":
            if self.memory is None:
                return self._down_local(order_id, name)
            text = self.memory.recall(str(args.get("query", "")))
            return self._resp(order_id, "done", text,
                              {"read_back": "recall returned from the "
                                            "local memory store"})
        if name == "memory-store":
            if self.memory is None:
                return self._down_local(order_id, name)
            claim = str(args.get("claim", ""))
            self.memory.remember(str(args.get("entity", "kevin")),
                                 claim, str(args.get("source", "bridge")))
            facts = self.memory.facts()
            verified = any(claim and claim in str(f.get("claim", ""))
                           for f in facts)
            return self._resp(order_id, "done",
                              {"stored": claim},
                              {"read_back_facts": len(facts),
                               "claim_present": verified})
        if name == "schedule":
            if self.schedule_book is None:
                return self._down_local(order_id, name)
            intent = self._schedule_intent(args)
            if intent is None:
                # Panel G4: the old branch ignored args and stamped
                # "done" over a read of upcoming(). Booking nothing
                # is a failure, never a success.
                return self._resp(
                    order_id, "failed", None, None,
                    "schedule order carried no bookable instruction: "
                    "pass args.text (a spoken-style instruction) or "
                    "args.title + args.when (ISO) — nothing was booked")
            record = self.schedule_book.book(intent)
            read_back = any(item.get("id") == record["id"]
                            for item in self.schedule_book._load())
            if not read_back:
                return self._resp(
                    order_id, "failed", None, None,
                    "booking did not read back from the schedule book")
            return self._resp(order_id, "done", record,
                              {"booked_id": record["id"],
                               "read_back": True,
                               "describe": intent.describe()})
        return self._resp(order_id, "failed", None, None,
                          f"capability {name!r} has no local executor")

    @staticmethod
    def _schedule_intent(args: dict) -> ScheduleIntent | None:
        """Build a booking intent from order args, or None.

        Two honest shapes: ``text`` (a spoken-style instruction the
        deterministic parser handles — it returns None rather than
        guessing) or structured ``title`` + ``when`` (ISO datetime).
        Anything else is not a booking and must not be stamped done.
        """
        text = str(args.get("text") or "")
        if text:
            return parse_schedule_intent(text)
        title = str(args.get("title") or "")
        when_raw = str(args.get("when") or "")
        if title and when_raw:
            try:
                when = datetime.fromisoformat(when_raw)
            except ValueError:
                return None
            invitees = args.get("invitees") or []
            return ScheduleIntent(
                title=title, when=when,
                kind=str(args.get("kind") or "event"),
                recurrence=args.get("recurrence") or None,
                invitees=[str(i) for i in invitees])
        return None

    def _down_local(self, order_id: str, name: str) -> dict:
        return self._resp(order_id, "down", None, None,
                          f"local executor for {name!r} is not wired "
                          "in this process")

    @staticmethod
    def _resp(order_id: str, status: str, result, verification,
              error: str | None = None) -> dict:
        out = {"id": order_id, "status": status, "result": result,
               "verification": verification}
        if error:
            out["error"] = error
        return out
