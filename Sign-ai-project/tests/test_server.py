"""Regression checks for measurement, retention and failed job cleanup."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import server


class ServerTests(unittest.TestCase):
    def test_each_engine_gets_three_independent_observations(self) -> None:
        values = (10, 40, 20, 90, 30, 60)
        runs = [{"wall_ms": n, "read_ms": 100 - n} for n in values]
        with patch.object(server, "ENGINE", Path(__file__)), patch.object(
            server, "measure", side_effect=runs
        ) as measure:
            py, cpp = server.benchmark(Path("in"), Path("py"), Path("cpp"))
        self.assertEqual([call.args[0][-1] for call in measure.call_args_list],
                         ["py", "cpp", "cpp", "py", "py", "cpp"])
        self.assertEqual(py, {"wall_ms": 30, "read_ms": 70})
        self.assertEqual(cpp, {"wall_ms": 40, "read_ms": 60})

    def test_cleanup_expires_only_old_job_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory, patch.object(server, "ROOT", Path(directory)):
            uploads, outputs = server.ROOT / "uploads", server.ROOT / "outputs"
            uploads.mkdir()
            outputs.mkdir()
            old = uploads / ("a" * 32 + ".bmp")
            manual = outputs / "python_demo.bmp"
            fresh = outputs / ("cpp_" + "b" * 32 + ".bmp")
            for path in (old, manual, fresh):
                path.touch()
            for path in (old, manual):
                os.utime(path, (100000, 100000))
            server.cleanup()
            self.assertFalse(old.exists())
            self.assertTrue(manual.exists() and fresh.exists())

    def test_invalid_bmp_and_missing_engine_leave_no_partial_job(self) -> None:
        sample = (server.ROOT / "tests" / "fixtures" / "skin_blob.bmp").read_bytes()
        with tempfile.TemporaryDirectory() as directory, patch.object(server, "ROOT", Path(directory)):
            (server.ROOT / "uploads").mkdir()
            (server.ROOT / "outputs").mkdir()
            with patch.object(server, "ENGINE", server.ROOT / "missing"):
                for body, code in ((b"BM", 422), (sample, 503)):
                    with self.assertRaises(server.RequestError) as caught:
                        server.process_image(body)
                    self.assertEqual(caught.exception.status, code)
                    self.assertEqual(list(server.ROOT.rglob("*.bmp")), [])
