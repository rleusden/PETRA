import os, threading, unittest, time, tempfile, io, struct
from pathlib import Path
from petra_lab import Lab, LabError, read, SIM, digest
from worker import frames, queue, secrets, Worker


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.lab = Lab(self.out, self.out / "none")
        self.d = dict(
            scenario="PT-002-Onboarding", profile=SIM, repeat=1, language="nl"
        )

    def wait(self, status):
        for _ in range(250):
            with self.lab.lock:
                if self.lab.state["status"] == status:
                    return
            time.sleep(0.05)
        self.fail(self.lab.state)

    def cmd(self, cmd):
        with self.lab.lock:
            s = self.lab.state
            self.lab.control(dict(cmd=cmd, index=s["index"], id=s["id"]))

    def test_onboarding(self):
        lab = self.lab
        clips = lab.prepare(self.d)
        self.assertEqual(len(clips), 5)
        lab.start(self.d, clips)
        self.wait("action")
        self.assertFalse((lab.folder / "transcript.jsonl").exists())
        with self.assertRaises(LabError):
            lab.start(self.d, clips)
        self.cmd("continue")
        self.wait("complete")
        for n, r in enumerate(lab.state["steps"][1:], 1):
            self.assertEqual(r["nlg"], f"Offline echo van {n}")
            self.assertEqual(
                digest(lab.folder / "audio" / r["response"]),
                digest(lab.folder / "audio" / r["sent"]),
            )
        for k, v in read(lab.folder / "manifest.json")["sha256"].items():
            self.assertEqual(digest(lab.folder / k), v)

    def test_manual_repeat_stop(self):
        self.d.update(manual=True, repeat=2)
        self.lab.start(self.d, self.lab.prepare(self.d))
        self.wait("action")
        self.assertEqual(len(self.lab.state["steps"]), 12)
        self.cmd("continue")
        self.wait("paused")
        self.cmd("stop")
        self.wait("aborted")

    def test_preflight(self):
        self.lab.scenarios[self.d["scenario"]]["steps"] = [
            dict(sample="missing_fixture_999")
        ]
        for lang in ("../", "nl"):
            with self.assertRaises(LabError):
                self.lab.prepare(dict(self.d, language=lang))

    def test_credentials(self):
        p = self.out / "env"
        p.write_text(
            "\n".join(
                f"export TUYA_{k}='{chr(120)*n}'"
                for k, n in [
                    ("PRODUCT_ID", 16),
                    ("OPENSDK_UUID", 20),
                    ("OPENSDK_AUTHKEY", 32),
                ]
            )
        )
        p.chmod(0o644)
        with self.assertRaises(LabError):
            secrets(p)
        p.chmod(0o600)
        self.assertEqual(len(secrets(p)), 3)

    def test_empty_asr(self):
        w = Worker({}, threading.Event())
        self.addCleanup(w.close)
        q = queue.Queue()
        frames(io.BytesIO(struct.pack(">cI", b"X", 0)), q)
        self.assertEqual(q.get(), ("X", b""))
        w.poll = lambda: ("X", b"")
        from unittest.mock import Mock

        w.proc = Mock()
        with self.assertRaisesRegex(LabError, "Geen spraak"):
            w.turn(b"00", lambda *a: None)
