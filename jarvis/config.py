"""Jarvis configuration. Plain dataclass, JSON-overridable.

Presence config lives here too: Roboto's bare floating head is the
face/presence (never boxed, never framed); the pie's core is Jarvis's
state display, mirroring Roboto's state. The reactor orb is RETIRED.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class PresenceConfig:
    form: str = "roboto-head"          # the face: Roboto's bare head
    character: str = "roboto"          # Kevin's character asset
    character_note: str = ("Roboto: bare floating head, no box/frame ever. "
                           "The pie's core is Jarvis's state display and "
                           "mirrors Roboto's state; the reactor orb is "
                           "retired, not a second character.")
    panels_enabled: bool = True        # pop-up panels + browser windows
    audio_reactive: bool = True        # core display driven by mic/TTS levels


@dataclass
class JarvisConfig:
    wake_word: str = "jarvis"
    memory_path: str = "state/memory"          # Memory in a Box directory
    schedule_path: str = "state/schedule.json"
    whisper_model: str = "tiny"                # ears bake-off default
    kokoro_voice: str = "am_michael"           # Kevin's established voice
    server_host: str = "127.0.0.1"
    server_port: int = 8765
    # Pairing token for the phone-client server (panel fix A9,
    # 2026-12-01; fail-closed Round 2): when set, every request must
    # carry it in the X-Jarvis-Pairing-Token header. Empty = no check
    # on loopback only — serve() REFUSES any non-loopback bind with
    # an empty token, so a token is required before binding LAN.
    server_pairing_token: str = ""
    # The swappable brain (llm.py, Kevin's call 2026-12-14): which
    # language-model backend the Brain consults. "qwen" = Kevin's
    # local Qwen4-35B-A3B via llama-server (the default brain);
    # "openai-compatible" = any OpenAI-shaped endpoint; "none" = no
    # model, the deterministic Brain alone (the pre-2026-12-14
    # behaviour, kept as the fallback/option). Empty llm_base_url /
    # llm_model mean "the backend's own default".
    llm_backend: str = "qwen"
    llm_base_url: str = ""
    llm_model: str = ""
    llm_temperature: float = 0.7
    llm_api_key: str = ""
    llm_timeout_s: float = 120.0
    presence: PresenceConfig = field(default_factory=PresenceConfig)

    @classmethod
    def load(cls, path: str | Path | None) -> "JarvisConfig":
        if path is None:
            return cls()
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        presence = PresenceConfig(**data.pop("presence", {}))
        return cls(presence=presence, **data)
