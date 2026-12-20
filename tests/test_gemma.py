import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import benchmark
import cache_policy
import gemma
import guard
import install
import models


class Local(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_profiles(self):
        for key in models.MODELS:
            cfg = gemma.config(key, self.root / "model with spaces", 65536)
            self.assertEqual(cfg["host"], "127.0.0.1")
            self.assertEqual(cfg["parallel"], 1)
            self.assertFalse(cfg["drop_oldest"] or cfg["truncate_middle"])
            args = cfg["args"]
            for flag, value in [("--max-context", "65536"), ("--kv", "fp16"), ("--tail-skip", "0"),
                                ("--skip-weight", "0"), ("--max-vram-mib", "7168")]:
                self.assertEqual(args[args.index(flag)+1], value)
            self.assertIn("--pool-uncached", args)

    def test_daily_fallback(self):
        with patch.multiple(gemma, RUN=self.root, SYSTEM=self.root/"default", DATA=self.root):
            self.assertEqual(gemma.daily("q8", 65536, False), {})
            (self.root/"default").touch()
            for key, window in [("q8", 2), ("qat", 4)]:
                (self.root/key).mkdir()
                (self.root/key/"assistant.gguf").touch()
                self.assertEqual(gemma.daily(key, 65536, False),
                                 dict(window=window, prefix_dir=self.root/"prefixes"/key/"65536"))
                self.assertEqual(gemma.daily(key, 65536, True), {})

    def test_pressure(self):
        from unittest.mock import Mock
        ps = Mock()
        ps.virtual_memory.return_value.wired = 4<<30
        ps.swap_memory.return_value.used = 0
        with patch.dict("sys.modules", psutil=ps), patch("guard.pressure", return_value=4), \
             patch("guard.wire_limit", return_value=16<<30):
            with self.assertRaisesRegex(RuntimeError, "critical"):
                guard.Guard().check()

    def test_iq4_profile(self):
        with patch.multiple(gemma, RUN=self.root, DATA=self.root, SYSTEM=self.root/"system.txt"):
            (self.root/"iq4").mkdir()
            (self.root/"iq4/assistant.gguf").touch()
            (self.root/"system.txt").touch()
            self.assertEqual(gemma.daily("iq4", 65536, False),
                             dict(prefix_dir=self.root/"prefixes/iq4/65536"))
            with self.assertRaises(ValueError):
                gemma.config("iq4", "model", 65536, window=2)
            cfg = gemma.config("iq4", "model", 65536)
            self.assertIn("--no-draft", cfg["args"])
            self.assertEqual(cfg["model_name"], "gemma-4-26b-a4b-iq4")
            self.assertEqual(cfg["tokenizer"], str(self.root/"iq4/tokenizer"))

    def test_mtp_windows(self):
        for key in models.ASSISTANTS:
            default = gemma.config(key, "model", 65536)
            self.assertIn("--no-draft", default["args"])
            self.assertFalse(default["mtp"])
            with patch("gemma.assistant", return_value=self.root/"draft.gguf") as lookup:
                for window in (2, 3, 4):
                    cfg = gemma.config(key, "model", 65536, bench=True, window=window)
                    lookup.assert_called_with(key)
                    args = cfg["args"]
                    self.assertTrue(cfg["mtp"])
                    self.assertNotIn("--no-draft", args)
                    self.assertEqual(cfg["drafting"], "mtp")
                    for flag, value in [("--window", window), ("--mtp-window", window),
                                        ("--kv", "fp16"), ("--skip-weight", 0), ("--tail-skip", 0),
                                        ("--lookup", 0), ("--max-context", 65536)]:
                        self.assertEqual(args[args.index(flag)+1], str(value))
                with self.assertRaises(ValueError):
                    gemma.config(key, "model", 65536, window=5)

    def test_assistant_mismatch(self):
        self.assertNotEqual(models.ASSISTANTS["q8"].digest, models.ASSISTANTS["qat"].digest)
        with patch.object(models, "RUN", self.root):
            (self.root/"qat").mkdir()
            (self.root/"qat/assistant.gguf").write_bytes(b"wrong")
            with self.assertRaises(RuntimeError):
                models.assistant("qat")

    def test_speculation(self):
        data = benchmark.speculation("GEMMA_SPEC 4 3 20 7 62")
        self.assertEqual(data["acceptance_pct"], 75)
        self.assertEqual(data["prefetch_used"], 7)
        self.assertIsNone(benchmark.speculation("GEMMA_SPEC 0 0 0 0 0")["acceptance_pct"])
        for invalid in ("", "GEMMA_SPEC 2 3 0 0 0"):
            with self.assertRaises(RuntimeError):
                benchmark.speculation(invalid)

    def test_lock(self):
        with patch.multiple(gemma, DATA=self.root, LOCK=self.root/"lock", STOP=self.root/"stop"):
            with gemma.ownership():
                with self.assertRaisesRegex(RuntimeError, "busy"), gemma.ownership():
                    pass
                self.assertTrue((self.root/"running").exists())
            self.assertFalse((self.root/"running").exists())

    def test_cap(self):
        self.assertEqual(guard.budget(64<<30, 4<<30), 7168)
        self.assertEqual(guard.budget(11<<30, 4<<30), 5888)
        with self.assertRaises(RuntimeError):
            guard.budget(10<<30, 5<<30)

    def test_swap_growth(self):
        with patch("guard.time.monotonic", side_effect=[5, 7, 10]), patch("guard.wire_limit", return_value=16<<30):
            from unittest.mock import Mock
            ps = Mock()
            ps.virtual_memory.return_value.wired = 4<<30
            ps.swap_memory.return_value.used = 0
            with patch.dict("sys.modules", psutil=ps):
                g = guard.Guard()
                ps.swap_memory.return_value.used = 600<<20
                g.check()
                g.check()
                with self.assertRaisesRegex(RuntimeError, "swap"):
                    g.check()

    def test_history_template(self):
        anchor = "{%- if thinking_text and thinking_gate -%}"
        rendered = cache_policy.cache_template(anchor)
        self.assertIn(r"<|channel>thought\n<channel|>", rendered)
        self.assertEqual(rendered, cache_policy.cache_template(rendered))
        for value in ["bad", anchor*2]:
            with self.assertRaises(ValueError):
                cache_policy.cache_template(value)

    def test_snapshot_quota_and_delete(self):
        folder = self.root / "q8/65536"
        other = self.root / "qat/16384"
        for p in [folder, other]:
            p.mkdir(parents=True)
        name = "chat-" + "a"*32 + ".bin"
        old = folder / name.replace("a"*32,"b"*32)
        old.write_bytes(b"old")
        os.utime(old, (100,100))
        (other / name).write_bytes(b"2")
        (folder / name).write_bytes(b"1")
        private = self.root / "unrelated"
        private.write_text("leave me")
        (folder / name.replace("a"*32,"c"*32)).symlink_to(private)
        cache_policy.maintain(folder, name, limit=2)
        self.assertFalse(old.exists())
        self.assertEqual(len(list(cache_policy.snapshots(self.root))), 2)
        iq4 = self.root / "iq4/65536"
        iq4.mkdir(parents=True)
        (iq4 / name).write_bytes(b"3")
        cache_policy.maintain(folder, name, delete=True)
        self.assertFalse((iq4 / name).exists())
        self.assertFalse(list(cache_policy.snapshots(self.root)))
        self.assertEqual(private.read_text(), "leave me")
        for bad in ["../"+name, name+"\n", "chat-x.bin", "", None]:
            with self.assertRaises(ValueError):
                cache_policy.maintain(folder, bad, delete=True)

    def test_resume(self):
        path = self.root / "model.gguf"
        part = self.root / "model.gguf.part"
        part.write_bytes(b"abc")
        digest = hashlib.sha256(b"abcd").hexdigest()
        with patch("install.run", side_effect=lambda *a: part.write_bytes(b"abcd")) as run:
            install.download(path, "url", digest, 4)
            self.assertIn("--continue-at", run.call_args.args)
            install.download(path, "url", digest, 4)
            self.assertEqual(run.call_count, 1)
        self.assertEqual(path.read_bytes(), b"abcd")
        with self.assertRaisesRegex(RuntimeError, "Checksum"):
            install.download(path, "url", "bad", 4)

    def test_modified_weights(self):
        with patch.object(models, "RUN", self.root):
            m = models.MODELS["q8"]
            p = self.root / m.name
            p.touch()
            with patch.dict(models.MODELS, q8=models.Model(m.repo, m.revision, m.name, 0, m.digest)):
                pack = self.root / "q8"
                (pack/"tokenizer").mkdir(parents=True)
                (pack/"tokenizer/chat_template.jinja").touch()
                models.save(pack/"verified.json", dict(models.identity(p), digest=m.digest))
                self.assertEqual(models.installed("q8"), p)
                p.write_bytes(b"tampered")
                with self.assertRaises(RuntimeError):
                    models.installed("q8")

    def test_native_metrics(self):
        self.assertEqual(benchmark.parse_io("GEMMA_IO 1048576 10 0 3 1 0 0\n")["gpu_hit_pct"], 75)
        for value in ("", "GEMMA_IO 7 4 6 3 4 1 0", "GEMMA_IO 7 4 6 3 4 0 9"):
            with self.assertRaises(RuntimeError):
                benchmark.parse_io(value)

    def test_recommendation(self):
        row = dict(model="q8", output=64, target=256, prompt=237, recall=True, tps=8,
                   skipped=0, deferred=0, swap_delta_mib=0, fallback_mib=0, uncached_calls=10)
        rows = [dict(row, type="writing"), dict(row, type="follow-up", cached=300)]
        self.assertTrue(benchmark.recommendation(rows, 1).startswith("Q8"))
        rows[1]["cached"] = 230
        self.assertTrue(benchmark.recommendation(rows, 1).startswith("No"))
        rows[1]["cached"] = 300
        rows[1]["recall"] = False
        self.assertTrue(benchmark.recommendation(rows, 1).startswith("No"))


if __name__ == "__main__":
    unittest.main()
