# -*- mode: python ; coding: utf-8 -*-
r"""PyInstaller spec for Jarvis.exe — Windows, onedir (portable folder).

Layout decision (README, "Build your Jarvis.exe"):

- **onedir, not onefile.** The build produces a ``Jarvis`` folder:
  ``Jarvis.exe`` + ``_internal`` (Python runtime + sherpa-onnx /
  ctranslate2 / onnxruntime native libs). Models (~1 GB) are NOT
  baked into the exe — first-run setup downloads them into
  ``models\`` beside the exe, and ``state\`` lives there too, so the
  folder is portable, user-writable, and zippable as-is (the Phone
  Hands portable-zip model). Onefile would also unpack to a temp dir
  on every launch and fight the beside-the-exe models layout.
- **console = True.** v1's desktop surface is a console: first-run
  setup prints what it fetched, the gate and server report there.
  A windowed build would hide exactly the output Kevin needs to see.
- **upx = False.** UPX-packed exes trip Windows antivirus false
  positives; not worth it for a local download.
- **torch is excluded.** The mouth runs Kokoro through sherpa-onnx,
  not the torch-based ``kokoro`` pip package; excluding torch keeps
  ~2 GB of dead weight out of the folder if it ever sneaks into the
  build environment.

This spec is validated by parsing (``python -m py_compile``) and by
the unit tests' manifest checks on the build VM; the actual Windows
binary can only be produced by running build-windows.bat on a
Windows machine (the Nitro).
"""

import os

from PyInstaller.utils.hooks import collect_all

ROOT = os.path.dirname(SPECPATH)  # repo root; this spec lives in packaging/

datas = []
binaries = []
hiddenimports = []
for _pkg in ("sherpa_onnx", "ctranslate2", "faster_whisper", "onnxruntime"):
    _d, _b, _h = collect_all(_pkg)
    datas += _d
    binaries += _b
    hiddenimports += _h

# The Jarvis package's own data files. Modules ride in the PYZ, but
# loose data files do not: without this entry the frozen exe would
# silently lose jarvis/data/lexicon-names.txt — custom_lexicon_path()
# returns None when the file is absent — and the Kokoro name-skip
# fix (Roboto saying "Kevin" / "Jarvis") would no-op on Windows.
datas += [(os.path.join(ROOT, "jarvis", "data", "lexicon-names.txt"),
           os.path.join("jarvis", "data"))]

# The command-center UI. The launcher starts the local server and
# opens the browser at it; the server serves presence-web/index.html
# from sys._MEIPASS when frozen (jarvis/server.py presence_web_dir).
# Without this entry the exe would boot to a 404 UI.
datas += [(os.path.join(ROOT, "presence-web", "index.html"),
           "presence-web")]

# The UI's vendored anime.js (v3.2.2, MIT — presence-web/vendor/).
# index.html loads it as vendor/anime.min.js and the server answers
# that one exact path; without this entry the frozen exe's UI would
# silently lose its spring motion (it degrades, but degraded is not
# the product). The LICENSE file rides along in the same folder.
datas += [(os.path.join(ROOT, "presence-web", "vendor"),
           os.path.join("presence-web", "vendor"))]

a = Analysis(
    [os.path.join(SPECPATH, "entry_jarvis.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["torch", "torchaudio", "tensorflow"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Jarvis",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    # No icon yet: Roboto artwork is Kevin's asset call, not the
    # build's. PyInstaller's default icon ships until he picks one.
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Jarvis",
)
