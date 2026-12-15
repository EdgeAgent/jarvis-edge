"""Packaging + first-run setup tests (Linux-runnable parts).

The Windows binary itself can only be built on Windows; everything
that decides *whether the build and the first run will work* — path
resolution, the model manifest, downloads, extraction, device
reporting, the launcher — is tested here.
"""

import hashlib
import http.server
import os
import sys
import tarfile
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jarvis import app_paths, setup_models  # noqa: E402
from jarvis.setup_models import (MANIFEST, ModelSpec, ModelStatus,  # noqa: E402
                                 SetupError, SetupReport,
                                 audio_device_report, download,
                                 ensure_model, extract_archive,
                                 wake_word_status)


# ----------------------------------------------------------------------
# app_paths
# ----------------------------------------------------------------------
class TestAppPaths(unittest.TestCase):
    def test_env_override_wins(self):
        with mock.patch.dict(os.environ, {"JARVIS_APP_HOME": "/tmp/jhome"}):
            self.assertEqual(app_paths.app_home(), Path("/tmp/jhome"))

    def test_bare_jarvis_home_is_ignored(self):
        # Regression (2026-11-28): this VM's own environment exports
        # JARVIS_HOME=/home/hatch for unrelated software. Honouring it
        # sent Kokoro's model lookup to the wrong folder.
        env = {"JARVIS_HOME": "/somewhere/else"}
        with mock.patch.dict(os.environ, env):
            os.environ.pop("JARVIS_APP_HOME", None)
            self.assertNotEqual(app_paths.app_home(),
                                Path("/somewhere/else"))
            self.assertEqual(app_paths.app_home(),
                             Path(app_paths.__file__).resolve().parents[1])

    def test_frozen_home_is_exe_dir(self):
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", "/games/Jarvis/Jarvis.exe"):
            os.environ.pop("JARVIS_APP_HOME", None)
            self.assertEqual(app_paths.app_home(), Path("/games/Jarvis"))

    def test_models_dir_env_override(self):
        with mock.patch.dict(os.environ,
                             {"JARVIS_APP_MODELS_DIR": "/tmp/jmodels"}):
            self.assertEqual(app_paths.models_dir(), Path("/tmp/jmodels"))


# ----------------------------------------------------------------------
# Model manifest + presence rules
# ----------------------------------------------------------------------
def _make_parakeet(root: Path):
    d = root / "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
    d.mkdir(parents=True)
    for part in ("encoder", "decoder", "joiner"):
        (d / f"{part}.int8.onnx").write_bytes(b"x")
    (d / "tokens.txt").write_text("a")
    return d


def _make_kokoro(root: Path):
    spec = {s.name: s for s in MANIFEST}["kokoro"]
    d = root / spec.dest
    d.mkdir(parents=True)
    (d / "model.onnx").write_bytes(b"x")
    (d / "voices.bin").write_bytes(b"x")
    (d / "tokens.txt").write_text("a")
    return d


class TestManifest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.specs = {s.name: s for s in MANIFEST}

    def test_manifest_shape(self):
        names = [s.name for s in MANIFEST]
        self.assertEqual(len(names), len(set(names)))
        for spec in MANIFEST:
            self.assertTrue(spec.urls, spec.name)
            for url in spec.urls:
                self.assertTrue(url.startswith("https://"), url)
            self.assertTrue(spec.degrade, spec.name)
        required = {s.name for s in MANIFEST if s.required}
        self.assertEqual(required, {"parakeet", "silero-vad"})
        silero = self.specs["silero-vad"]
        self.assertEqual(silero.sha256, setup_models.SILERO_VAD_SHA256)
        self.assertEqual(len(silero.sha256), 64)

    def test_presence_rules(self):
        for spec in MANIFEST:
            self.assertFalse(spec.present(self.tmp), spec.name)
        _make_parakeet(self.tmp)
        _make_kokoro(self.tmp)
        (self.tmp / "silero_vad.onnx").write_bytes(b"x" * 200_000)
        (self.tmp / "smart-turn-v3.0.onnx").write_bytes(b"x" * 2_000_000)
        for spec in MANIFEST:
            self.assertTrue(spec.present(self.tmp), spec.name)

    def test_parakeet_incomplete_is_absent(self):
        d = _make_parakeet(self.tmp)
        (d / "tokens.txt").unlink()
        self.assertFalse(self.specs["parakeet"].present(self.tmp))


# ----------------------------------------------------------------------
# download / extract / ensure
# ----------------------------------------------------------------------
class _Server:
    def __enter__(self):
        self.payloads = {}
        payloads = self.payloads

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path in payloads:
                    body = payloads[self.path]
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, *args):
                pass

        self.httpd = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever,
                         daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"


class TestDownload(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_download_and_hash_ok(self):
        body = b"jarvis-model-bytes" * 100
        with _Server() as srv:
            srv.payloads["/m.bin"] = body
            dest = download(srv.url("/m.bin"), self.tmp / "m.bin",
                            sha256=hashlib.sha256(body).hexdigest(),
                            log=lambda *a: None)
        self.assertEqual(dest.read_bytes(), body)
        self.assertFalse((self.tmp / "m.bin.part").exists())

    def test_hash_mismatch_discards(self):
        with _Server() as srv:
            srv.payloads["/m.bin"] = b"whatever"
            with self.assertRaises(SetupError):
                download(srv.url("/m.bin"), self.tmp / "m.bin",
                         sha256="0" * 64, log=lambda *a: None)
        self.assertFalse((self.tmp / "m.bin").exists())
        self.assertFalse((self.tmp / "m.bin.part").exists())

    def test_http_error_raises(self):
        with _Server() as srv:
            with self.assertRaises(SetupError):
                download(srv.url("/nope"), self.tmp / "m.bin",
                         log=lambda *a: None)


class TestExtract(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def _tarball(self, top: str) -> Path:
        src = self.tmp / "src" / top
        src.mkdir(parents=True)
        (src / "model.onnx").write_bytes(b"x")
        archive = self.tmp / "a.tar.bz2"
        with tarfile.open(archive, "w:bz2") as tar:
            tar.add(src, arcname=top)
        return archive

    def test_extract_renames_mismatched_folder(self):
        # The real Kokoro archives extract to kokoro-en-v0_19 while
        # the mouth looks for sherpa-onnx-kokoro-en-v0_19.
        archive = self._tarball("kokoro-en-v0_19")
        out = self.tmp / "models"
        out.mkdir()
        extract_archive(archive, out, "sherpa-onnx-kokoro-en-v0_19",
                        log=lambda *a: None)
        self.assertTrue(
            (out / "sherpa-onnx-kokoro-en-v0_19" / "model.onnx").exists())

    def test_extract_matching_folder(self):
        archive = self._tarball("dest-dir")
        out = self.tmp / "models"
        out.mkdir()
        extract_archive(archive, out, "dest-dir", log=lambda *a: None)
        self.assertTrue((out / "dest-dir" / "model.onnx").exists())


class TestEnsureModel(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.spec = ModelSpec(
            name="smart-turn", dest="smart-turn-v3.0.onnx", kind="file",
            urls=("http://example.invalid/st.onnx",), required=False,
            degrade="no smart turn")

    def test_present_short_circuits(self):
        (self.tmp / "smart-turn-v3.0.onnx").write_bytes(b"x" * 2_000_000)

        def boom(*a, **k):
            raise AssertionError("downloader must not be called")

        status = ensure_model(self.spec, self.tmp, downloader=boom,
                              log=lambda *a: None)
        self.assertEqual(status.state, "present")

    def test_check_only_reports_missing(self):
        status = ensure_model(self.spec, self.tmp, check_only=True,
                              log=lambda *a: None)
        self.assertEqual(status.state, "missing")
        self.assertIn("smart turn", status.degrade)

    def test_download_success(self):
        def fake_download(url, dest, sha256=None, log=print):
            Path(dest).write_bytes(b"x" * 2_000_000)
            return Path(dest)

        status = ensure_model(self.spec, self.tmp,
                              downloader=fake_download,
                              log=lambda *a: None)
        self.assertEqual(status.state, "downloaded")

    def test_all_urls_fail_reports_missing_with_errors(self):
        def bad_download(url, dest, sha256=None, log=print):
            raise SetupError("boom")

        status = ensure_model(self.spec, self.tmp, downloader=bad_download,
                              log=lambda *a: None)
        self.assertEqual(status.state, "missing")
        self.assertIn("boom", status.detail)


# ----------------------------------------------------------------------
# Wake word + audio devices + report
# ----------------------------------------------------------------------
class TestSetupReports(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_wake_word_paths(self):
        status = wake_word_status(self.tmp)
        self.assertEqual(status["path"], "transcript")
        (self.tmp / "jarvis.onnx").write_bytes(b"x")
        status = wake_word_status(self.tmp)
        self.assertEqual(status["path"], "openwakeword")

    def test_audio_report_unknown_off_windows(self):
        report = audio_device_report(platform="linux")
        self.assertEqual(report["status"], "unknown")
        self.assertIsNone(report["input_devices"])

    def test_audio_report_windows(self):
        report = audio_device_report(platform="win32",
                                     counts_fn=lambda: (1, 2))
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["output_devices"], 2)
        report = audio_device_report(platform="win32",
                                     counts_fn=lambda: (0, 1))
        self.assertEqual(report["status"], "warn")
        self.assertTrue(any("microphone" in n.lower()
                            for n in report["notes"]))
        report = audio_device_report(platform="win32",
                                     counts_fn=lambda: (1, 0))
        self.assertEqual(report["status"], "warn")
        self.assertTrue(any("speakers" in n.lower()
                            for n in report["notes"]))

    def test_audio_report_winmm_failure_is_unknown(self):
        def boom():
            raise OSError("no winmm")

        report = audio_device_report(platform="win32", counts_fn=boom)
        self.assertEqual(report["status"], "unknown")

    def test_report_ready_logic(self):
        report = SetupReport(models=[
            ModelStatus("parakeet", "present", True),
            ModelStatus("kokoro", "missing", False, degrade="no voice"),
        ])
        self.assertTrue(report.ready)
        report.models.append(ModelStatus("silero-vad", "missing", True))
        self.assertFalse(report.ready)
        text = "\n".join(report.lines())
        self.assertIn("MISSING", text)
        self.assertIn("no voice", text)


# ----------------------------------------------------------------------
# Launcher behaviour
# ----------------------------------------------------------------------
class TestLauncher(unittest.TestCase):
    def test_args_delegate_to_cli(self):
        from jarvis import launcher
        with mock.patch("jarvis.cli.main", return_value=7) as cli_main:
            self.assertEqual(launcher.main(["say", "hello"]), 7)
        cli_main.assert_called_once_with(["say", "hello"])

    def test_no_args_runs_setup_then_serves(self):
        from jarvis import launcher
        report = SetupReport(
            models=[], wake_word={"path": "transcript", "note": "n"},
            audio={"platform": "linux", "input_devices": None,
                   "output_devices": None, "status": "unknown",
                   "notes": []}, models_dir="/tmp")
        served = {}

        class FakeServer:
            def serve_forever(self):
                served["yes"] = True

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"JARVIS_APP_HOME": tmp}), \
                mock.patch("jarvis.setup_models.run_setup",
                           return_value=report), \
                mock.patch("jarvis.cli._brain") as brain_fn, \
                mock.patch("jarvis.server.serve",
                           return_value=FakeServer()):
            brain_fn.return_value.gate = object()
            with mock.patch("builtins.print"):
                self.assertEqual(launcher.main([]), 0)
        self.assertTrue(served.get("yes"))


# ----------------------------------------------------------------------
# Mouth: Windows SAPI fallback + Kokoro lexicon discovery
# ----------------------------------------------------------------------
class TestMouthPackaging(unittest.TestCase):
    def test_windows_detects_powershell_sapi(self):
        import shutil
        from jarvis.mouth import SystemTTSMouth
        real_which = shutil.which
        with mock.patch.object(sys, "platform", "win32"), \
                mock.patch.object(shutil, "which",
                                  lambda name: "powershell.exe"
                                  if name == "powershell"
                                  else real_which(name)):
            cmd = SystemTTSMouth._detect()
        self.assertEqual(cmd[0], "powershell")
        self.assertIn("System.Speech", cmd[-1])

    def test_kokoro_files_collect_lexicon(self):
        from jarvis.mouth import KokoroMouth
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "model.onnx").write_bytes(b"x")
            (d / "voices.bin").write_bytes(b"x")
            (d / "tokens.txt").write_text("a")
            (d / "lexicon-us-en.txt").write_text("a")
            (d / "lexicon-zh.txt").write_text("a")
            files = KokoroMouth(sherpa_model_dir=d)._sherpa_files()
        self.assertEqual(len(files["lexicon"]), 2)


# ----------------------------------------------------------------------
# Build assets exist and say what the README claims they say
# ----------------------------------------------------------------------
class TestSmartTurnFeatures(unittest.TestCase):
    def test_whisper_log_mel_shape(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy not installed")
        from jarvis.audio_frontend import whisper_log_mel
        feats = whisper_log_mel([0.05] * 16000, 16000)
        self.assertEqual(feats.shape, (80, 800))
        self.assertTrue(np.isfinite(feats).all())
        # 11 s of audio is windowed to the last 8 s — same shape.
        feats = whisper_log_mel([0.05] * 11 * 16000, 16000)
        self.assertEqual(feats.shape, (80, 800))


class TestBuildAssets(unittest.TestCase):
    root = Path(__file__).resolve().parents[1]

    def test_spec_and_entry_compile(self):
        import py_compile
        for name in ("packaging/jarvis.spec", "packaging/entry_jarvis.py"):
            py_compile.compile(self.root / name, doraise=True)

    def test_spec_key_decisions(self):
        spec = (self.root / "packaging" / "jarvis.spec").read_text()
        self.assertIn('name="Jarvis"', spec)
        self.assertIn("console=True", spec)
        self.assertIn("upx=False", spec)
        self.assertIn("collect_all", spec)
        for pkg in ("sherpa_onnx", "ctranslate2", "faster_whisper",
                    "onnxruntime"):
            self.assertIn(pkg, spec)
        # The custom Kokoro names lexicon must be bundled as data, or
        # the frozen exe silently loses the Kevin/Jarvis name fix.
        self.assertIn("lexicon-names.txt", spec)

    def test_build_script_gates_on_tests(self):
        bat = (self.root / "build-windows.bat").read_text()
        self.assertIn("unittest discover", bat)
        self.assertIn("jarvis.spec", bat)
        self.assertIn("Jarvis-portable.zip", bat)
        # tests must run before PyInstaller in the script
        self.assertLess(bat.index("unittest discover"),
                        bat.index("PyInstaller --clean"))


if __name__ == "__main__":
    unittest.main()
