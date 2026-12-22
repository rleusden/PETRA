"""PETRA Lab, standalone loopback dashboard for TuyaOpen."""

import argparse, datetime, hashlib, json, os, re, secrets, shutil, subprocess, threading, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from worker import Worker, LabError, wav, secrets as credentials

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
VERSION = "0.1.0-alpha1"
SIM = "Offline echo"
ACTIVE = ("running", "action", "paused", "stopping")


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def encode(v):
    return json.dumps(v, ensure_ascii=False)


def save(p, v):
    tmp = p.with_suffix(".tmp")
    tmp.write_text(encode(v) + "\n")
    tmp.replace(p)


def append(p, v):
    with p.open("a") as f:
        f.write(encode(v) + "\n")


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check(ok, msg):
    if not ok:
        raise LabError(msg)


class Lab:
    def __init__(self, out, config):
        self.out = out.resolve()
        self.out.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.token = secrets.token_urlsafe(32)
        self.scenarios = {
            p.stem: read(p) for p in sorted((ROOT / "scenarios").glob("*.json"))
        }
        self.profiles = read(config) if config.exists() else {}
        for p in self.profiles.values():
            for k in ("binary", "credentials", "cwd"):
                p[k] = Path(p[k]).expanduser().resolve()
            p["simulation"] = False
        self.profiles[SIM] = dict(
            simulation=True,
            binary=HERE / "simulator.py",
            cwd=self.out,
            character="Audio-echo",
        )
        self.state = {}
        for path in self.out.glob("*/results.json"):
            s = read(path)
            if s["status"] in ACTIVE:
                s.update(status="interrupted", message="Server gestopt tijdens de run")
                save(path, s)

    def history(self):
        return sorted(
            [p.parent.name for p in self.out.glob("*/results.json")], reverse=True
        )

    def profile(self, k):
        p = self.profiles[k]
        return {
            key: p[key]
            for key in (
                "simulation",
                "character",
                "voice",
                "language",
                "model",
                "region",
                "child_safety",
            )
            if key in p
        }

    def prepare(self, d):
        name = d["scenario"]
        lang = d["language"]
        key = d["profile"]
        check(
            name in self.scenarios
            and lang in ("nl", "de", "en")
            and key in self.profiles,
            "Onbekende selectie",
        )
        p = self.profiles[key]
        scenario = self.scenarios[name]
        check(1 <= int(d["repeat"]) <= 20, "Kies 1–20 herhalingen")
        check(shutil.which("ffmpeg"), "Installeer FFmpeg")
        if not p["simulation"]:
            check(
                p["binary"].is_file() and os.access(p["binary"], os.X_OK),
                "Bouw eerst de TuyaOpen-worker",
            )
            check(
                (p["cwd"] / "tuyadb/tuyadb").is_file(),
                "Gekoppelde tuyadb ontbreekt in werkmap",
            )
            credentials(p["credentials"])
        clips = {}
        base = ROOT / "audiolibrary" / lang
        for step in scenario["steps"]:
            if "action" in step:
                continue
            sample = re.sub("_(nl|en|de)$", "", step["sample"])
            check(re.fullmatch("[a-zA-Z0-9_-]+", sample), "Ongeldige sample")
            paths = [
                base / (s + "." + ext)
                for s in (sample + "_" + lang, sample)
                for ext in ("wav", "mp3")
            ]
            path = next((x for x in paths if x.is_file()), None)
            check(path, f"Ontbreekt in {lang}: {sample} (.wav of .mp3)")
            raw = path.read_bytes()
            r = subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-protocol_whitelist",
                    "pipe",
                    "-i",
                    "pipe:0",
                    "-t",
                    "61",
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-f",
                    "s16le",
                    "pipe:1",
                ],
                input=raw,
                capture_output=True,
                timeout=12,
            )
            check(
                not r.returncode and 0 < len(r.stdout) <= 1920000,
                "Ongeldige audio of langer dan 60 s: " + sample,
            )
            clips[step["step_id"]] = (path, raw, r.stdout)
        check(clips, "Geen vragen")
        return clips

    def write(self):
        save(self.folder / "results.json", self.state)

    def event(self, kind, **data):
        append(
            self.folder / "events.jsonl",
            dict(at=now(), event=kind, step=self.state.get("index"), **data),
        )

    def start(self, d, clips):
        check(self.state.get("status") not in ACTIVE, "Run al actief")
        name = d["scenario"]
        key = d["profile"]
        sc = self.scenarios[name]
        rid = (
            datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S_")
            + name
            + "_"
            + secrets.token_hex(4)
        )
        self.folder = self.out / rid
        audio = self.folder / "audio"
        audio.mkdir(parents=True)
        cfg = dict(
            profile=key,
            **self.profile(key),
            source="operator",
            language_test=d["language"],
            repeat=int(d["repeat"]),
            mode="manual" if d.get("manual") else "automatic",
            backend="offline" if key == SIM else "tuyaopen",
        )
        steps = []
        for rep in range(1, cfg["repeat"] + 1):
            for step in sc["steps"]:
                row = dict(
                    id=step["step_id"],
                    rep=rep,
                    status="waiting",
                    action=step.get("action", ""),
                    seconds=step.get("seconds", 0),
                )
                if not row["action"]:
                    path, raw, pcm = clips[row["id"]]
                    idx = f"{len(steps)+1:03}"
                    original = idx + "-original" + path.suffix
                    (audio / original).write_bytes(raw)
                    wav(audio / (idx + "-sent.wav"), pcm)
                    row.update(
                        original=original,
                        sent=idx + "-sent.wav",
                        sample=path.name,
                        asr="",
                        nlg="",
                        timing={},
                    )
                steps.append(row)
        save(self.folder / "configuration.json", cfg)
        save(self.folder / "scenario.json", sc)
        save(self.folder / "assessment.json", {})
        self.state = dict(
            id=rid,
            status="running",
            index=0,
            steps=steps,
            config=cfg,
            message="Start",
            started=now(),
            pause=False,
        )
        self.stop = threading.Event()
        self.write()
        self.event("start")
        threading.Thread(target=self.execute, args=(clips,), daemon=True).start()
        return dict(id=rid)

    def control(self, d):
        s = self.state
        check(s.get("id") == d["id"] and s.get("status") in ACTIVE, "Run niet actief")
        cmd = d["cmd"]
        if cmd == "stop":
            self.stop.set()
            s.update(status="stopping", message="Stoppen…")
        elif cmd == "pause" and s["status"] == "running":
            s["pause"] = True
        elif (
            cmd == "continue"
            and s["status"] in ("paused", "action")
            and d["index"] == s["index"]
        ):
            if s["status"] == "action":
                row = s["steps"][s["index"]]
                row.update(
                    status="confirmed",
                    note=str(d.get("note", ""))[:1500],
                    confirmed=now(),
                )
                self.event("confirmed", note=row["note"])
            s.update(status="running", pause=False)
        else:
            raise LabError("Stap is inmiddels gewijzigd")
        self.event(cmd)
        self.write()
        return {}

    def execute(self, clips):
        s = self.state
        cfg = s["config"]
        w = Worker(self.profiles[cfg["profile"]], self.stop)
        end = "complete"
        msg = "Technisch voltooid · beoordeel de antwoorden"
        try:
            for i, row in enumerate(s["steps"]):
                with self.lock:
                    s["index"] = i
                    if self.stop.is_set():
                        raise LabError("Afgebroken")
                    if row["action"]:
                        s.update(status="action", message=row["action"])
                    elif s["pause"] or cfg["mode"] == "manual":
                        s.update(status="paused", message="Gereed voor " + row["id"])
                    self.write()
                while not self.stop.is_set() and s["status"] in ("paused", "action"):
                    time.sleep(0.1)
                if self.stop.is_set():
                    raise LabError("Afgebroken")
                if row["action"]:
                    continue
                with self.lock:
                    row.update(status="running", started=now())
                    s["message"] = "Worker verbinden…" if not w.proc else row["id"]
                    self.write()
                if not w.proc:
                    w.start()

                def emit(k, value, ms):
                    with self.lock:
                        label = {
                            "U": "upload",
                            "A": "asr",
                            "S": "nlg_start",
                            "D": "nlg_chunk",
                            "Z": "nlg_stop",
                            "B": "pcm_start",
                            "E": "pcm_stop",
                        }[k]
                        row["timing"][label] = ms
                        if k == "A":
                            row["asr"] = value
                        if k in "SDZ":
                            row["nlg"] += value
                        s["message"] = row["id"] + " · " + label
                        self.event(label, ms=ms, text=value)
                        self.write()

                self.event("turn_start")
                pcm = w.turn(clips[row["id"]][2], emit)
                fn = f"{i+1:03}-response.wav"
                wav(self.folder / "audio" / fn, pcm)
                with self.lock:
                    row.update(
                        status="done",
                        response=fn,
                        duration=round(len(pcm) / 32000, 3),
                        ended=now(),
                    )
                    append(self.folder / "transcript.jsonl", row)
                    self.event("turn_done")
                    self.write()
                if self.stop.wait(float(row["seconds"])):
                    raise LabError("Afgebroken")
        except Exception as e:
            end = "failed"
            msg = (
                str(e)
                if isinstance(e, LabError)
                else "Technische fout: " + type(e).__name__
            )
        finally:
            w.close()
            with self.lock:
                if self.stop.is_set():
                    end = "aborted"
                    msg = "Afgebroken"
                for row in s["steps"]:
                    if row["status"] == "running":
                        row["status"] = end
                s.update(status=end, message=msg, ended=now())
                self.event(end, message=msg)
                self.write()
                files = [
                    p
                    for p in self.folder.rglob("*")
                    if p.is_file() and p.name != "assessment.json"
                ]
                save(
                    self.folder / "manifest.json",
                    dict(
                        version=VERSION,
                        sdk="3e034c2" if cfg["backend"] == "tuyaopen" else None,
                        sha256={
                            str(p.relative_to(self.folder)): digest(p) for p in files
                        },
                    ),
                )


def handler(lab):
    class API(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, obj, typ="application/json", code=200):
            b = obj if isinstance(obj, bytes) else encode(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", typ)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            )
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def folder(self, rid):
            check(rid in lab.history(), "Onbekende run")
            return lab.out / rid

        def do_GET(self):
            try:
                host = self.headers.get("Host", "")
                check(
                    re.fullmatch(r"(localhost|127\.0\.0\.1)(:[0-9]+)?", host),
                    "Gebruik localhost",
                )
                url = urlsplit(self.path)
                q = dict((k, v[0]) for k, v in parse_qs(url.query).items())
                if url.path == "/petra.webp":
                    return self.reply((HERE / "web" / "petra.webp").read_bytes(), "image/webp")
                if url.path in ("/", "/app.js", "/style.css"):
                    f = url.path[1:] or "index.html"
                    return self.reply(
                        (HERE / "web" / f).read_bytes(),
                        {
                            "html": "text/html",
                            "js": "text/javascript",
                            "css": "text/css",
                        }[f.split(".")[1]]
                        + "; charset=utf-8",
                    )
                with lab.lock:
                    if url.path == "/init":
                        return self.reply(
                            dict(
                                token=lab.token,
                                profiles={k: lab.profile(k) for k in lab.profiles},
                                scenarios=lab.scenarios,
                                version=VERSION,
                            )
                        )
                    if url.path == "/state":
                        rid = q.get("id") or lab.state.get("id")
                        path = self.folder(rid) if rid else None
                        return self.reply(
                            dict(
                                run=read(path / "results.json") if path else {},
                                assessment=(
                                    read(path / "assessment.json") if path else {}
                                ),
                                history=lab.history(),
                                active=(
                                    lab.state.get("id")
                                    if lab.state.get("status") in ACTIVE
                                    else None
                                ),
                            )
                        )
                    if url.path == "/audio":
                        check(
                            re.fullmatch(r"\d+-(sent|response)\.wav", q["file"]),
                            "Ongeldige audio",
                        )
                        return self.reply(
                            (self.folder(q["id"]) / "audio" / q["file"]).read_bytes(),
                            "audio/wav",
                        )
                self.send_error(404)
            except (KeyError, LabError, OSError):
                self.send_error(400)

        def do_POST(self):
            try:
                check(
                    self.headers.get("X-Lab") == lab.token
                    and self.headers.get("Origin") == "http://" + self.headers["Host"],
                    "Ververs het dashboard",
                )
                n = int(self.headers["Content-Length"])
                check(0 < n <= 8192, "Ongeldige invoer")
                d = json.loads(self.rfile.read(n))
                cmd = d["cmd"]
                if cmd in ("check", "start"):
                    clips = lab.prepare(d)
                with lab.lock:
                    if cmd == "check":
                        return self.reply(dict(count=len(clips)))
                    if cmd == "start":
                        return self.reply(lab.start(d, clips))
                    if cmd == "assess":
                        folder = self.folder(d["id"])
                        path = folder / "assessment.json"
                        data = read(path)
                        idx = int(d["index"])
                        check(
                            0 <= idx < len(read(folder / "results.json")["steps"]),
                            "Ongeldige stap",
                        )
                        check(
                            d["result"] in ("open", "pass", "fail", "unknown"),
                            "Ongeldige beoordeling",
                        )
                        data[str(idx)] = dict(
                            at=now(), result=d["result"], note=str(d["note"])[:1500]
                        )
                        save(path, data)
                        return self.reply({})
                    return self.reply(lab.control(d))
            except LabError as e:
                self.reply(dict(error=str(e)), code=400)
            except Exception:
                self.reply(
                    dict(error="Controleer de invoer, werkmap en audio."), code=400
                )

    return API


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument(
        "--profiles", type=Path, default=Path.home() / ".config/petra-lab/profiles.json"
    )
    parser.add_argument("--output", type=Path, default=Path.home() / "petra-lab-runs")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    import fcntl

    guard = (args.output / ".lock").open("a")
    fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    app = Lab(args.output, args.profiles)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler(app))
    print(f"PETRA Lab {VERSION}  http://127.0.0.1:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        if app.state.get("status") in ACTIVE:
            app.stop.set()
            for _ in range(50):
                if app.state.get("status") not in ACTIVE:
                    break
                time.sleep(0.1)
        server.server_close()
