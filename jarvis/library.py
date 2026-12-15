"""JARVIS'S OWN LIBRARY — one searchable index of its artefacts.

Build round, 2026-12-01 (spec: LIBRARY INDEX closure). The index
lives at ``state/library/index.json`` under the app home: a JSON
manifest, one entry per artefact —

    {"name", "kind" (spec|link|script|workflow|pack),
     "path_or_url", "summary", "updated"}

Jarvis searches the manifest, not the filesystem at large; Pip's
filing system stays Pip's. ``build_index`` scans the named roots and
(re)writes the manifest; ``search`` does plain keyword matching over
name + summary. Summaries come from the file itself (first heading
or first non-empty line) — never invented.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

_KIND_BY_SUFFIX = {".md": "spec", ".txt": "spec", ".py": "script",
                   ".cjs": "script", ".js": "script", ".json": "pack",
                   ".n8n.json": "workflow"}


def _summary(path: Path) -> str:
    """First heading + first body line, from the file itself."""
    try:
        parts: list[str] = []
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            text = line.strip().lstrip("#").strip()
            if text:
                parts.append(text)
            if len(parts) == 2:
                break
        return " — ".join(parts)[:160]
    except OSError:
        return ""


def _kind(path: Path) -> str:
    if path.name.endswith(".n8n.json"):
        return "workflow"
    return _KIND_BY_SUFFIX.get(path.suffix.lower(), "pack")


def build_index(roots: list[str | Path], out_path: str | Path) -> list[dict]:
    entries: list[dict] = []
    seen: set[str] = set()
    for raw in roots:
        root = Path(raw)
        if not root.exists():
            continue
        files = [root] if root.is_file() else sorted(
            p for p in root.rglob("*") if p.is_file()
            and "__pycache__" not in p.parts
            and p.suffix.lower() in _KIND_BY_SUFFIX)
        for path in files:
            key = str(path)
            if key in seen:
                continue
            seen.add(key)
            entries.append({
                "name": path.name,
                "kind": _kind(path),
                "path_or_url": key,
                "summary": _summary(path),
                "updated": datetime.fromtimestamp(
                    path.stat().st_mtime, timezone.utc).isoformat(
                        timespec="seconds"),
            })
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    return entries


def load_index(index_path: str | Path) -> list[dict]:
    path = Path(index_path)
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def search(entries: list[dict], query: str) -> list[dict]:
    words = [w for w in re.split(r"\W+", query.lower()) if w]
    if not words:
        return []
    hits = []
    for entry in entries:
        haystack = f"{entry.get('name', '')} {entry.get('summary', '')}".lower()
        if all(w in haystack for w in words):
            hits.append(entry)
    return hits
