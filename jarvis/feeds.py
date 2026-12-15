"""HUD FEEDS — the data behind the HUD's five v1 slices.

Build round, 2026-12-01 (spec: BRIDGE / FEED TRANSPORT + the BUILD
CONTRACT feed table). One builder per v1 slice — SYSTEM, BRAIN,
PIPELINES, CONNECTIONS, AGENTS. Every feed carries its own
``last_updated`` stamp, which the slice displays.

THE DATA RULE, enforced here: a feed is built only from a real local
source. A slice whose source is absent returns ``status: "no_feed"``
with the reason — never a plausible-looking invented number. Where a
sub-value has no source (PIPELINES visitor status), it is reported as
the string ``"NO FEED"`` inside an otherwise live feed, exactly as
the contract's feed table rules.

Stdlib only, like the rest of the package.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import socket
from datetime import datetime, timezone
from pathlib import Path

SLICES = ("system", "brain", "pipelines", "connections", "agents")

# A source is LIVE only when its newest real activity is inside this
# window; older than that it is STALE, and a source with no activity
# evidence at all is NO FEED. Status is derived from the sources —
# never from the fact that a directory merely exists (panel G8).
LIVE_WINDOW_SECONDS = 24 * 3600


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(
        timespec="seconds")


def _health(newest_ts: float | None) -> str:
    if newest_ts is None:
        return "NO FEED"
    age = datetime.now(timezone.utc).timestamp() - newest_ts
    return "LIVE" if age <= LIVE_WINDOW_SECONDS else "STALE"


def _base(slice_name: str, status: str) -> dict:
    return {"slice": slice_name, "status": status, "last_updated": _now()}


def feed_system() -> dict:
    """Host diagnostics off THIS host, read live from the OS.

    In VM dev builds this is the VM; on the Nitro it is the Nitro.
    The feed says which host it describes — it never pretends to be
    the other machine (contract feed table, SYSTEM row).
    """
    out = _base("system", "live")
    out["host"] = socket.gethostname()
    out["host_note"] = "diagnostics describe this host"
    data: dict = {"platform": platform.system(),
                  "cpu_count": os.cpu_count()}
    try:
        load1, load5, load15 = os.getloadavg()
        data["load"] = {"1m": round(load1, 2), "5m": round(load5, 2),
                        "15m": round(load15, 2)}
        if data["cpu_count"]:
            data["load_pct"] = round(100.0 * load1 / data["cpu_count"], 1)
    except OSError:
        data["load"] = None
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        mem: dict[str, int] = {}
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] in ("MemTotal:", "MemAvailable:"):
                mem[parts[0].rstrip(":")] = int(parts[1])  # kB
        if "MemTotal" in mem and "MemAvailable" in mem and mem["MemTotal"]:
            used = mem["MemTotal"] - mem["MemAvailable"]
            data["memory"] = {
                "total_mb": mem["MemTotal"] // 1024,
                "used_mb": used // 1024,
                "used_pct": round(100.0 * used / mem["MemTotal"], 1),
            }
    uptime = Path("/proc/uptime")
    if uptime.exists():
        data["uptime_seconds"] = int(float(
            uptime.read_text(encoding="utf-8").split()[0]))
    usage = shutil.disk_usage("/")
    data["disk"] = {"total_gb": round(usage.total / 1e9, 1),
                    "used_gb": round(usage.used / 1e9, 1),
                    "used_pct": round(100.0 * usage.used / usage.total, 1)}
    out["data"] = data
    return out


def feed_brain(graph_path: str | Path) -> dict:
    """The canonical Brain graph: ~/workspace/brain/graph.json."""
    path = Path(graph_path)
    out = _base("brain", "live")
    if not path.exists():
        out["status"] = "no_feed"
        out["reason"] = f"brain graph not found: {path}"
        out["data"] = None
        return out
    graph = json.loads(path.read_text(encoding="utf-8"))
    nodes = graph.get("nodes", [])
    by_category: dict[str, int] = {}
    for node in nodes:
        by_category[node.get("category", "unknown")] = \
            by_category.get(node.get("category", "unknown"), 0) + 1
    # Panel G9: the dashboard draws the Obsidian-style graph, so the
    # feed must send the EDGES, not just their count. The canonical
    # graph keys edges from/to; some exports use source/target —
    # normalise to from/to either way. Bounded, and the bound is
    # labelled when it bites.
    raw_edges = graph.get("edges", [])
    edges = [{"from": e.get("from", e.get("source")),
              "to": e.get("to", e.get("target"))} for e in raw_edges]
    out["data"] = {
        "nodes": len(nodes),
        "edges": len(raw_edges),
        "by_category": by_category,
        # The stamp the slice shows: the brain-sync time, not feed time.
        "graph_last_synced": graph.get("last_synced"),
        "node_sample": [{"id": n.get("id"), "label": n.get("label"),
                         "category": n.get("category")}
                        for n in nodes[:150]],
        "edge_sample": edges[:600],
        "edges_sampled": len(edges) > 600,
    }
    out["last_updated"] = graph.get("last_synced") or out["last_updated"]
    return out


def _latest_files(directory: Path, limit: int = 8) -> list[dict]:
    files = [p for p in directory.rglob("*") if p.is_file()]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": str(p.relative_to(directory)),
             "modified": _iso(p.stat().st_mtime)}
            for p in files[:limit]]


def _newest_ts(directory: Path) -> float | None:
    newest: float | None = None
    for p in directory.rglob("*"):
        if p.is_file():
            ts = p.stat().st_mtime
            if newest is None or ts > newest:
                newest = ts
    return newest


# Pipeline stage evidence (panel G10): the SALES pipeline's stages are
# derived from the real artifacts the machine leaves behind — scan
# logs, sourcing sheets, send/pitch/cadence logs, the reply watch
# state. PAID has no local ledger source, so it ships as NO FEED
# rather than an invented zero or an invented tick.
STAGE_PATTERNS: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "sales": [
        ("scan", ("scan",)),
        ("qualify", ("sourcing",)),
        ("send", ("send-log", "pitch-log", "cadence")),
        ("reply", ("reply",)),
        ("paid", ()),
    ],
}


def _stage_evidence(directory: Path,
                    patterns: tuple[str, ...]) -> tuple[float | None, str | None]:
    """Newest file under directory whose name matches a pattern."""
    best_ts: float | None = None
    best_name: str | None = None
    for p in directory.rglob("*"):
        if not p.is_file():
            continue
        name = p.name.lower()
        if "draft" in name:
            continue  # a draft is not pipeline activity
        if any(pat in name for pat in patterns):
            ts = p.stat().st_mtime
            if best_ts is None or ts > best_ts:
                best_ts, best_name = ts, str(p.relative_to(directory))
    return best_ts, best_name


def _pipeline_stages(name: str, directory: Path) -> list[dict] | None:
    spec = STAGE_PATTERNS.get(name)
    if spec is None:
        return None
    stages: list[dict] = []
    for stage, patterns in spec:
        if not patterns:
            stages.append({"name": stage, "state": "NO FEED",
                           "last_activity": None, "evidence": None,
                           "reason": "no local source for this stage "
                                     "on this host"})
            continue
        ts, evidence = _stage_evidence(directory, patterns)
        stages.append({"name": stage, "state": _health(ts),
                       "last_activity": _iso(ts) if ts else None,
                       "evidence": evidence})
    return stages


def feed_pipelines(source_dirs: dict[str, str | Path]) -> dict:
    """Pipeline sources: name -> local directory holding the
    pipeline's real artifacts and run logs.

    SALES is the only v1 pipeline with a real feed (contract). A
    named source whose directory is missing is reported per-pipeline
    as NO FEED. Visitor status has no analytics source anywhere in
    the stack, so it ships as NO FEED (contract feed table).

    Panel G8/G10: each pipeline's stamp and health come from its
    newest real activity — never from fetch time or from the
    directory merely existing — and SALES carries its stage flow
    (scan → qualify → send → reply → paid) derived from the
    artifacts each stage leaves behind.
    """
    out = _base("pipelines", "live")
    pipelines: dict[str, dict] = {}
    any_live = False
    newest_overall: float | None = None
    for name, raw in source_dirs.items():
        directory = Path(raw)
        if directory.exists():
            any_live = True
            newest = _newest_ts(directory)
            if newest is not None and (newest_overall is None
                                       or newest > newest_overall):
                newest_overall = newest
            pipelines[name] = {
                "status": "live",
                "health": _health(newest),
                "last_activity": _iso(newest) if newest else None,
                "recent": _latest_files(directory),
                "stages": _pipeline_stages(name, directory),
            }
        else:
            pipelines[name] = {"status": "NO FEED",
                               "reason": f"source not found: {directory}"}
    if not any_live:
        out["status"] = "no_feed"
        out["reason"] = "no pipeline source directory exists on this host"
    if newest_overall is not None:
        out["last_updated"] = _iso(newest_overall)
    out["data"] = {"pipelines": pipelines,
                   "visitor_status": "NO FEED — no analytics source exists"}
    return out


def feed_connections(connector_dirs: list[str | Path]) -> dict:
    """Connector inventory from the connector docs on this host.

    Real, checkable state: which connectors are configured (their
    docs/directories exist). This is NOT a live API probe and does
    not claim one — ``check`` says exactly what was checked. Platforms
    cannot be embedded; the HUD module deep-links out (contract).

    Panel G5/G6: the count is an INVENTORY count (connector docs in
    the catalog), never a "linked" claim. Each named platform carries
    its view (Gmail is MAIL, never a social — the views are assigned
    here, in the data, not left to a UI filter) and a state taken
    from the inventory: IN CATALOG when a connector exists for it,
    NO FEED when none does. No other state is asserted, because no
    other source exists.
    """
    out = _base("connections", "live")
    names: set[str] = set()
    for raw in connector_dirs:
        directory = Path(raw)
        if directory.exists():
            names.update(p.name for p in directory.iterdir() if p.is_dir())
    if not names:
        out["status"] = "no_feed"
        out["reason"] = "no connector directory found on this host"
        out["data"] = None
        return out
    platforms = []
    for pname, view, dirs in PLATFORM_CONNECTORS:
        matched = next((d for d in dirs if d in names), None)
        platforms.append({
            "name": pname, "view": view,
            "state": "IN CATALOG" if matched else "NO FEED",
            "connector": matched})
    out["data"] = {"check": "connector docs present on this host "
                            "(inventory only — not a live API probe)",
                   "count": len(names),
                   "connectors": sorted(names),
                   "platforms": platforms}
    return out


# The Connections slice's platforms (spec §6): name, view, and the
# connector directories that evidence it. Views are data, assigned
# once, here: SOCIALS / MAIL / PHONE / DEV / WORKSPACE. Gmail is
# MAIL — never a social (Kevin's standing correction). LinkedIn has
# no connector in the catalog, so it honestly reports NO FEED.
PLATFORM_CONNECTORS: list[tuple[str, str, tuple[str, ...]]] = [
    ("Facebook", "SOCIALS", ("facebook_cli",)),
    ("Instagram", "SOCIALS", ("instagram",)),
    ("Messenger", "SOCIALS", ("messenger_read",)),
    ("X", "SOCIALS", ()),
    ("WhatsApp", "SOCIALS", ()),
    ("YouTube", "SOCIALS", ()),
    ("TikTok", "SOCIALS", ()),
    ("LinkedIn", "SOCIALS", ()),
    ("Gmail", "MAIL", ("gmail",)),
    ("AgentMail", "MAIL", ("custom.agentmail",)),
    ("Vapi", "PHONE", ("custom.vapi",)),
    ("GitHub", "DEV", ("github", "custom.github-git")),
    ("Cloudflare", "DEV", ("cloudflare", "custom.cloudflare")),
    ("Calendar", "WORKSPACE", ("google_calendar",)),
    ("Drive", "WORKSPACE", ("google_drive",)),
]


def feed_agents(source_dirs: list[str | Path]) -> dict:
    """Jarvis local state directories — memory, library and schedule
    state files on this host.

    Panel G8: this feed used to present itself as agent "run logs".
    It is not run logs and no longer claims to be: it shows the
    local state Jarvis itself keeps on disk, with each source's
    stamp and health derived from its newest real file activity.
    """
    out = _base("agents", "live")
    sources: dict[str, dict] = {}
    any_live = False
    newest_overall: float | None = None
    for raw in source_dirs:
        directory = Path(raw)
        if directory.exists():
            any_live = True
            newest = _newest_ts(directory)
            if newest is not None and (newest_overall is None
                                       or newest > newest_overall):
                newest_overall = newest
            sources[directory.name] = {
                "status": "live",
                "health": _health(newest),
                "last_activity": _iso(newest) if newest else None,
                "recent": _latest_files(directory)}
        else:
            sources[directory.name] = {"status": "NO FEED",
                                       "reason": f"not found: {directory}"}
    if not any_live:
        out["status"] = "no_feed"
        out["reason"] = "no agent state source exists on this host"
        out["data"] = None
        return out
    if newest_overall is not None:
        out["last_updated"] = _iso(newest_overall)
    out["data"] = {"sources": sources,
                   "note": "Jarvis local state directories (memory / "
                           "library / schedule state) — not run logs"}
    return out


def default_sources(home: str | Path | None = None) -> dict:
    """Where the feeds look on Pip's VM (the bridge host)."""
    root = Path(home) if home else Path.home()
    ws = root / "workspace"
    return {
        "brain_graph": ws / "brain" / "graph.json",
        "pipeline_dirs": {
            # The pipeline's goal root: its stage artifacts live in
            # files/ and hidden_files/ under it.
            "sales": ws / "goals" / "clients-for-agencylead-ca",
        },
        "connector_dirs": [Path("/opt/hatch/connectors"),
                           ws / "custom-connectors"],
        "agent_dirs": [ws / "jarvis" / "state"],
    }


def all_feeds(sources: dict | None = None) -> dict[str, dict]:
    src = sources or default_sources()
    return {
        "system": feed_system(),
        "brain": feed_brain(src["brain_graph"]),
        "pipelines": feed_pipelines(src["pipeline_dirs"]),
        "connections": feed_connections(src["connector_dirs"]),
        "agents": feed_agents(src["agent_dirs"]),
    }


def one_feed(name: str, sources: dict | None = None) -> dict:
    if name not in SLICES:
        return {"slice": name, "status": "no_feed",
                "last_updated": _now(),
                "reason": f"unknown slice {name!r}; v1 slices: "
                          f"{', '.join(SLICES)}"}
    return all_feeds(sources)[name]
