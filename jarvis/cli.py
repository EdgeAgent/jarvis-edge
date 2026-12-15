"""Jarvis CLI.

    jarvis ears-test <wav> [--model tiny]   the ears bake-off, one file
    jarvis say <words...>                   one text turn through the brain
    jarvis schedule list                    what's booked
    jarvis gate list                        what's waiting at the gate
    jarvis serve [--host --port]            phone-client server
    jarvis feeds [slice]                    HUD feeds (real or NO FEED)
    jarvis bridge <order.json>              run one bridge work order
    jarvis library build|search <words>     Jarvis's own library index
    jarvis super <feeds|bridge|library|gate|schedule> ...
                                            the super CLI: the single
                                            command surface (§5.6)
    jarvis demo                             full loop with fake ears/mouth
    jarvis setup [--check]                  first-run setup: models,
                                            wake word, audio devices
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .app_paths import app_home
from .brain import Brain
from .config import JarvisConfig
from .ears import FakeEars, ears_test
from .gate import Gate
from .llm import build_llm_backend
from .memory_adapter import open_memory
from .mouth import FakeMouth
from .scheduler import ScheduleBook
from .loop import VoiceLoop


def _brain(config: JarvisConfig) -> Brain:
    base = app_home()
    memory = open_memory(base / config.memory_path)
    return Brain(memory=memory, gate=Gate(),
                 schedule_book=ScheduleBook(base / config.schedule_path),
                 llm=build_llm_backend(config))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jarvis")
    parser.add_argument("--config", default=None)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("ears-test")
    p.add_argument("wav")
    p.add_argument("--model", default="tiny")

    p = sub.add_parser("say")
    p.add_argument("words", nargs="+")

    sub.add_parser("schedule").add_subparsers(dest="sub").add_parser("list")
    sub.add_parser("gate").add_subparsers(dest="sub").add_parser("list")

    p = sub.add_parser("serve")
    p.add_argument("--host", default=None)
    p.add_argument("--port", type=int, default=None)

    sub.add_parser("demo")

    p = sub.add_parser("feeds")
    p.add_argument("slice", nargs="?", default=None)

    p = sub.add_parser("bridge")
    p.add_argument("order", help="path to a work-order JSON file, or - "
                                 "for stdin")

    p = sub.add_parser("library")
    lib = p.add_subparsers(dest="sub", required=True)
    lib.add_parser("build")
    lp = lib.add_parser("search")
    lp.add_argument("words", nargs="+")

    # The super CLI (§5.6, SPEC settled Round 2): ONE command surface;
    # `jarvis super X ...` runs the same handlers as the plain
    # subcommands. The two servers (phone server :8765, RO's
    # jarvis_host :8771) are its transports, not separate surfaces.
    p = sub.add_parser("super")
    sup = p.add_subparsers(dest="sub", required=True)
    sp = sup.add_parser("feeds")
    sp.add_argument("slice", nargs="?", default=None)
    sp = sup.add_parser("bridge")
    sp.add_argument("order")
    sp = sup.add_parser("library")
    slib = sp.add_subparsers(dest="sub2", required=True)
    slib.add_parser("build")
    slp = slib.add_parser("search")
    slp.add_argument("words", nargs="+")
    sup.add_parser("gate").add_subparsers(dest="sub2").add_parser("list")
    sup.add_parser("schedule").add_subparsers(dest="sub2").add_parser("list")

    p = sub.add_parser("setup")
    p.add_argument("--check", action="store_true",
                   help="report model/device status without downloading")
    p.add_argument("--models-dir", default=None)

    args = parser.parse_args(argv)
    config = JarvisConfig.load(args.config)

    if args.cmd == "ears-test":
        results = ears_test(args.wav, model=args.model)
        print(json.dumps(results, indent=2))
        return 0

    if args.cmd == "setup":
        from .setup_models import run_setup
        report = run_setup(models_dir=args.models_dir,
                           check_only=args.check)
        for line in report.lines():
            print(line)
        return 0 if report.ready else 1

    # -- feeds / bridge / library run without a brain ---------------
    if args.cmd in ("feeds", "super") and getattr(args, "sub", None) != "gate" \
            and getattr(args, "sub", None) != "schedule" \
            and (args.cmd == "feeds" or args.sub == "feeds"):
        from .feeds import all_feeds, one_feed
        print(json.dumps(one_feed(args.slice) if args.slice
                         else all_feeds(), indent=2))
        return 0

    if args.cmd == "bridge" or (args.cmd == "super" and args.sub == "bridge"):
        from .bridge import Bridge
        raw = sys.stdin.read() if args.order == "-" else \
            Path(args.order).read_text(encoding="utf-8")
        order = json.loads(raw)
        base = app_home()
        # Panel fix round G1: the bridge MUST be built with a real
        # Gate. Building it gateless used to make the bridge's gate
        # check silently skip — the shipped surface failed open. The
        # bridge now also refuses gated work when gate is None, so
        # the safe construction is the only construction.
        bridge = Bridge(memory=open_memory(base / config.memory_path),
                        schedule_book=ScheduleBook(base / config.schedule_path),
                        gate=Gate(),
                        seen_path=base / "state" / "bridge-seen.json")
        print(json.dumps(bridge.handle(order), indent=2))
        return 0

    if args.cmd == "library" or (args.cmd == "super" and args.sub == "library"):
        from .library import build_index, load_index, search
        base = app_home()
        index_path = base / "state" / "library" / "index.json"
        sub = args.sub if args.cmd == "library" else args.sub2
        if sub == "build":
            yf = Path.home() / "workspace" / "your_files"
            roots = [Path(__file__).resolve().parent.parent / "docs",
                     yf / "jarvis-hud-spec-2026-12-01.md",
                     yf / "jarvis-tightening-run-2026-12-01.md",
                     yf / "jarvis-others-research-2026-12-01.md",
                     yf / "jarvis-architecture-panel-round2-2026-12-01.md"]
            entries = build_index(roots, index_path)
            print(f"Library index: {len(entries)} entries -> {index_path}")
            return 0
        hits = search(load_index(index_path), " ".join(args.words))
        for hit in hits:
            print(f"[{hit['kind']}] {hit['name']} — {hit['summary']}")
            print(f"        {hit['path_or_url']}")
        if not hits:
            print("No library entries match. "
                  "(Run `jarvis library build` if the index is stale.)")
        return 0

    brain = _brain(config)

    if args.cmd == "super" and args.sub == "gate":
        args.cmd = "gate"
    if args.cmd == "super" and args.sub == "schedule":
        args.cmd = "schedule"

    if args.cmd == "say":
        reply = brain.handle(" ".join(args.words))
        print(reply.speech)
        return 0

    if args.cmd == "schedule":
        for item in brain.schedule_book.upcoming():
            print(f"{item['when']}  {item['kind']:8}  {item['title']}"
                  f"{'  (' + item['recurrence'] + ')' if item['recurrence'] else ''}")
        return 0

    if args.cmd == "gate":
        pending = brain.gate.pending()
        if not pending:
            print("Gate is clear — nothing waiting on Kevin.")
        for action in pending:
            print(f"{action['id']}  [{action['kind']}]  {action['title']}")
        return 0

    if args.cmd == "serve":
        from .server import serve
        from .voice import VoiceBinder
        host = args.host or config.server_host
        port = args.port or config.server_port
        # Voice binding (2026-12-01): the binder is built around THIS
        # process's Brain, so its gate IS the gate /gate/approve
        # serves — the host gate of panel R2, never a fresh one.
        binder = VoiceBinder(brain)
        server = serve(brain, brain.gate, host, port,
                       pairing_token=config.server_pairing_token,
                       binder=binder)
        print(f"Jarvis phone-client server on http://{host}:{port} "
              "(POST /say, POST /voice, GET /gate, POST /gate/approve)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0

    if args.cmd == "demo":
        ears = FakeEars("jarvis, remind me tomorrow at 9 am to call Nolan")
        mouth = FakeMouth()
        loop = VoiceLoop(ears, mouth, brain, config)
        reply = loop.run_once("demo.wav", require_wake_word=True)
        print("Heard ->", ears.text)
        print("Jarvis ->", reply.speech if reply else "(no reply)")
        reply2 = loop.handle_text("yes")
        print("Jarvis ->", reply2.speech)
        print("Core display while speaking:", loop.core_frame().mode)
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
