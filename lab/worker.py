"""One private native process per run. Never relay SDK stdout or credentials."""

import os, re, subprocess, time, threading, queue, tempfile, fcntl, shutil, wave
from pathlib import Path


class LabError(Exception):
    pass


def secrets(path):
    if not path.is_file() or path.stat().st_mode & 0o077:
        raise LabError("credentials.env ontbreekt of vereist chmod 600")
    values = {}
    for line in path.read_text().splitlines():
        m = re.fullmatch(
            r"""\s*(?:export\s+)?(TUYA_PRODUCT_ID|TUYA_OPENSDK_UUID|TUYA_OPENSDK_AUTHKEY)=['"]?([a-zA-Z0-9]+)['"]?\s*""",
            line,
        )
        if m:
            values[m[1]] = m[2]
    if [
        len(values.get(k, ""))
        for k in ("TUYA_PRODUCT_ID", "TUYA_OPENSDK_UUID", "TUYA_OPENSDK_AUTHKEY")
    ] != [16, 20, 32]:
        raise LabError("Controleer PID, UUID en AuthKey in credentials.env")
    return values


def wav(path, data):
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", ""))
        f.writeframes(data)


def frames(pipe, events):
    try:
        while h := pipe.read(5):
            n = int.from_bytes(h[1:], "big")
            if len(h) != 5 or n > 2**20:
                break
            b = pipe.read(n)
            if len(b) != n:
                break
            events.put((chr(h[0]), b))
    finally:
        pipe.close()
        events.put(("!", b""))


class Worker:
    def __init__(self, profile, stop):
        self.events = queue.Queue()
        self.stop = stop
        self.proc = None
        self.tmp = tempfile.TemporaryDirectory()
        self.pcm = Path(self.tmp.name) / "input.pcm"
        self.profile = profile
        self.lock = None

    def start(self):
        p = self.profile
        env = {
            "PATH": os.defpath,
            "HOME": str(Path.home()),
            "LANG": "C.UTF-8",
            "PETRA_PCM": str(self.pcm),
        }
        cmd = [p["binary"]]
        if p.get("simulation"):
            import sys

            cmd = [sys.executable, p["binary"]]
        else:
            env.update(secrets(p["credentials"]))
        self.lock = (p["cwd"] / ".petra-lab.lock").open("a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise LabError("Agentprofiel is al in gebruik")
        r, w = os.pipe()
        env["PETRA_FD"] = str(w)
        try:
            self.proc = subprocess.Popen(
                cmd,
                cwd=p["cwd"],
                env=env,
                stdin=subprocess.PIPE,
                pass_fds=(w,),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            os.close(r)
            raise
        finally:
            os.close(w)
        threading.Thread(
            target=frames, args=(os.fdopen(r, "rb"), self.events), daemon=True
        ).start()
        until = time.monotonic() + 50
        while time.monotonic() < until:
            if self.poll()[0] == "R":
                return
        raise LabError(
            "AI-client niet gereed. Controleer koppeling, netwerk en werkmap."
        )

    def poll(self):
        if self.stop.is_set():
            raise LabError("Afgebroken")
        try:
            k, b = self.events.get(timeout=0.1)
        except queue.Empty:
            return "", b""
        if k == "!":
            raise LabError("Worker gestopt")
        return k, b

    def turn(self, pcm, emit):
        if not self.events.empty():
            raise LabError("Laat event tussen vragen. Controleer sessie.")
        self.pcm.write_bytes(pcm)
        audio = bytearray()
        self.proc.stdin.write(b"T")
        self.proc.stdin.flush()
        start = last = time.monotonic()
        flags = set()
        while time.monotonic() - start < 90:
            k, b = self.poll()
            if k:
                last = time.monotonic()
                if k == "X":
                    raise LabError("Geen spraak herkend (ASR leeg / Please again)")
                if k == "F":
                    raise LabError("Audio-upload mislukt")
                if k == "P":
                    audio.extend(b)
                    if len(audio) > 16000 * 2 * 300:
                        raise LabError("Audio langer dan 5 minuten")
                    flags.discard("E")
                else:
                    if k == "B":
                        flags.discard("E")
                    if k == "S":
                        flags.discard("Z")
                    flags.add(k)
                    emit(
                        k,
                        b.rstrip(b"\0").decode("utf8", "replace"),
                        round((last - start) * 1000),
                    )
            elif flags.issuperset("UAEZ") and audio and time.monotonic() - last > 1:
                if len(audio) % 2:
                    raise LabError("Onvolledig PCM-frame")
                return bytes(audio)
            if "A" not in flags and time.monotonic() - start > 20:
                raise LabError("Geen ASR-event binnen 20 s")
        raise LabError("Time-out op volledig antwoord (tekst en audio)")

    def close(self):
        if self.proc:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
            try:
                self.proc.wait(2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        if self.lock:
            self.lock.close()
        self.tmp.cleanup()
