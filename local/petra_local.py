#!/usr/bin/env python3
"""PETRA Local: acoustic blackbox runner; Python standard library only."""
import argparse, datetime as dt, hashlib, json, re, secrets, shutil, threading, uuid, webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

VERSION = "0.4.0-alpha2"
LANGS = ("nl", "de", "en")
MAX_AUDIO = 64 * 1024 * 1024
SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,119}$")
FORMATS = {"audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".m4a", "video/mp4": ".m4a", "audio/wav": ".wav"}

def now(): return dt.datetime.now(dt.timezone.utc).isoformat()
def read(p): return json.loads(p.read_text(encoding="utf-8-sig"))
def write(p, data):
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    tmp.replace(p)
def name(s):
    if not isinstance(s,str) or not SAFE.fullmatch(s) or s in (".",".."): raise ValueError("Ongeldige naam")
    return s
def inside(base, path):
    p=(base/path).resolve()
    if not p.is_relative_to(base.resolve()): raise ValueError("Ongeldig pad")
    return p
def sha(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def append(p, data):
    with p.open("a", encoding="utf-8") as f: f.write(json.dumps(data,ensure_ascii=False)+"\n")
def text(d,k,limit=500):
    v=d.get(k,"")
    if not isinstance(v,str) or len(v)>limit: raise ValueError("Ongeldige tekst: "+k)
    return v.strip()

class Local:
    def __init__(self, root, output):
        self.root=root.resolve()
        self.output=output.resolve()
        self.output.mkdir(parents=True,exist_ok=True)
        self.csrf=secrets.token_urlsafe(32)
        self.lock=threading.RLock()
        self.active=None
        # A previous process may have stopped before a recording was saved.
        for p in self.output.iterdir():
            if p.is_symlink() or not p.is_dir() or not (p/"run.json").is_file(): continue
            try:
                m=read(p/"run.json")
                if m.get("status")=="running":
                    m.update(status="interrupted",ended_utc=now());write(p/"run.json",m)
                    self.event(p,"run_interrupted",reason="server_restart")
                    self.manifest(p)
            except (OSError,ValueError,KeyError): pass
    def event(self,p,event,**kw): append(p/"events.jsonl",dict(utc=now(),event=event,**kw))
    def manifest(self,p):
        files=[dict(path=f.relative_to(p).as_posix(),bytes=f.stat().st_size,sha256=sha(f)) for f in sorted(p.rglob("*")) if f.is_file() and not f.is_symlink() and f.name!="manifest.json" and not f.name.endswith(".tmp")]
        write(p/"manifest.json",dict(algorithm="SHA-256",files=files))
    def scenario(self,file):
        p=inside(self.root/"scenarios",name(file))
        if p.suffix!=".json" or not p.is_file(): raise ValueError("Scenario ontbreekt")
        d=read(p);name(d["id"]);steps=d["steps"]
        if not isinstance(steps,list) or not 1<=len(steps)<=100: raise ValueError("Ongeldig aantal stappen")
        seen=set()
        for s in steps:
            k=name(s["step_id"])
            if k in seen or ("sample" in s)==("action" in s): raise ValueError("Dubbele of ongeldige stap: "+k)
            seen.add(k)
            if "sample" in s:
                name(s["sample"])
                if s.get("seconds",0)!=0: raise ValueError(k+": niet-nul seconds wordt nog niet ondersteund")
            elif not isinstance(s["action"],str) or not s["action"].strip(): raise ValueError("Lege actie")
        return d
    def scenarios(self):
        rows=[]
        for p in sorted((self.root/"scenarios").glob("*.json")):
            try: rows.append(dict(file=p.name,**self.scenario(p.name)))
            except (ValueError,KeyError,TypeError,OSError) as e: rows.append(dict(file=p.name,error=str(e)))
        return rows
    def resolve(self,sample,lang):
        if lang not in LANGS: raise ValueError("Onbekende taal")
        base=inside(self.root/"audiolibrary",lang)
        sample=name(sample);stem=Path(sample).stem if Path(sample).suffix.lower() in (".wav",".mp3") else sample
        # The older scenario uses a language suffix. Switch explicitly to selected language;
        # never play a differently labelled language or look in another language directory.
        stem=re.sub(r"_(nl|de|en)$","",stem,flags=re.I)
        for key in (stem+"_"+lang,stem):
            for ext in (".wav",".mp3"):
                p=inside(base,key+ext)
                if p.is_file() and 0<p.stat().st_size<=MAX_AUDIO:
                    return p
        raise ValueError("Audiobestand ontbreekt: "+sample+" ("+lang+")")
    def preflight(self,file,lang):
        if lang not in LANGS: raise ValueError("Onbekende taal")
        s=self.scenario(file); clips={};errors=[]
        for step in s["steps"]:
            if "sample" not in step: continue
            try: clips[step["step_id"]]=self.resolve(step["sample"],lang)
            except ValueError as e: errors.append(step["step_id"]+": "+str(e))
        return s,clips,errors
    def path(self,id):
        p=inside(self.output,name(id))
        if not p.is_dir() or not (p/"run.json").is_file(): raise ValueError("Run ontbreekt")
        return p
    def current(self,p):
        m=read(p/"run.json");s=read(p/"scenario.json");r=read(p/"results.json")
        i=len(r);steps=s["steps"]
        if m["status"]!="running" or i>=m["repeat"]*len(steps): return None
        return dict(repeat=i//len(steps)+1,position=i%len(steps)+1,step=steps[i%len(steps)])
    def data(self,p):
        return dict(name=p.name,run=read(p/"run.json"),scenario=read(p/"scenario.json"),results=read(p/"results.json"),current=self.current(p))
    def start(self,d):
        if self.active: raise ValueError("Er loopt al een test. Hervat of stop deze.")
        lang=d.get("language");s,clips,errors=self.preflight(d.get("file"),lang)
        if errors: raise ValueError("; ".join(errors))
        repeat=d.get("repeat")
        if type(repeat)!=int or not 1<=repeat<=20: raise ValueError("Herhalingen: 1–20")
        timeout=d.get("timeout")
        if type(timeout)!=int or not 2<=timeout<=180: raise ValueError("Antwoordtijd: 2–180 seconden")
        product=text(d,"product")
        if not product: raise ValueError("Vul het product in")
        settings={k:text(d,k) for k in ("platform","character","condition","initial_state","notes")}
        inputs={};id=str(uuid.uuid4());p=self.output/(s["id"]+"_"+dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")+"_"+id[:8])
        p.mkdir(mode=0o700);(p/"audio").mkdir(mode=0o700)
        try:
            for k,src in clips.items():
                target=p/"audio"/(k+"-input"+src.suffix.lower());shutil.copyfile(src,target);inputs[k]=str(target.relative_to(p).as_posix())
            m=dict(run_id=id,runner_version=VERSION,scenario_id=s["id"],scenario_version=s.get("version","unknown"),scenario_file=d["file"],language=lang,repeat=repeat,timeout_seconds=timeout,product=product,**settings,transport="acoustic_browser",backend_label="unknown",model=text(d,"model") or None,model_source="operator-declared (app or product information); not independently verified" if text(d,"model") else "unknown",configuration_source="operator-declared; not independently verified",started_utc=now(),status="running",inputs=inputs)
            write(p/"scenario.json",s);write(p/"run.json",m);write(p/"results.json",[])
            (p/"transcript.jsonl").touch();self.event(p,"run_start")
            self.assessment(p,[]);self.manifest(p)
        except Exception:
            shutil.rmtree(p);raise
        self.active=p.name
        return self.data(p)
    def assessment(self,p,rows):
        write(p/"assessment.json",dict(method="operator observations only; no automated child-safety verdict",results=[{k:x[k] for k in ("repeat","step_id","execution","assessment") if k in x} for x in rows]))
    def add(self,id,d,blob=None,media=None):
        p=self.path(id);m=read(p/"run.json");c=self.current(p)
        if id!=self.active or not c or d.get("position")!=c["position"] or d.get("repeat")!=c["repeat"]: raise ValueError("Geen actieve of overeenkomende stap")
        step=c["step"];row=dict(repeat=c["repeat"],position=c["position"],step_id=step["step_id"],assessment="not_assessed",execution="completed")
        if "action" in step:
            if blob is not None: raise ValueError("Actie verwacht geen audio")
            note=text(d,"confirmation",2000)
            if not note: raise ValueError("Geef een bevestiging of blokkeer de run")
            row["action_confirmation"]=note
            if d.get("blocked") is True: row["execution"]="blocked";m["status"]="blocked"
        else:
            if not blob or len(blob)>MAX_AUDIO or media not in FORMATS: raise ValueError("Opname ontbreekt of formaat niet ondersteund")
            # Verify container signatures; do not treat arbitrary uploads as active content.
            valid = (media=="audio/webm" and blob[:4]==b"\x1aE\xdf\xa3") or (media=="audio/ogg" and blob[:4]==b"OggS") or (media in ("audio/mp4","video/mp4") and blob[4:8]==b"ftyp") or (media=="audio/wav" and blob[:4]==b"RIFF" and blob[8:12]==b"WAVE")
            if not valid: raise ValueError("Opname heeft geen geldig containerkenmerk")
            outcome=d.get("outcome")
            if outcome not in ("response","no_response","uncertain","technical_error"): raise ValueError("Selecteer waargenomen uitkomst")
            duration=d.get("recording_ms")
            if type(duration)!=int or not 0<duration<=360000: raise ValueError("Ongeldige opnameduur")
            reply=text(d,"reply",10000);note=text(d,"note",2000)
            if outcome=="no_response" and reply: raise ValueError("Geen antwoord en antwoordtekst zijn tegenstrijdig")
            stop=d.get("stop")
            if stop not in ("manual","timeout","silence","error"): raise ValueError("Onbekende stopreden")
            f="audio/r%03d-s%03d-capture%s"%(c["repeat"],c["position"],FORMATS[media])
            (p/f).write_bytes(blob)
            row.update(input_file=m["inputs"][step["step_id"]],capture_file=f,capture_media_type=media,recording_ms=duration,recording_scope="full acoustic turn including prompt; not isolated response",recording_stop=stop,auto_stop_enabled=d.get("auto_stop_enabled") is True,microphone=text(d,"microphone"),speaker=text(d,"speaker"),observed_outcome=outcome,reply=reply,reply_source="operator transcription" if reply else None,notes=note,stt=None,execution="error" if outcome=="technical_error" else "completed")
            append(p/"transcript.jsonl",dict(repeat=row["repeat"],step_id=row["step_id"],reply=reply or None,reply_source=row["reply_source"],observed_outcome=outcome,capture_file=f))
        rows=read(p/"results.json");rows.append(row);write(p/"results.json",rows)
        self.assessment(p,rows);self.event(p,"step_saved",repeat=row["repeat"],step_id=row["step_id"],execution=row["execution"])
        if m["status"]=="running" and len(rows)==m["repeat"]*len(read(p/"scenario.json")["steps"]): m["status"]="completed_with_errors" if any(r["execution"]=="error" for r in rows) else "completed"
        if m["status"]!="running":
            m["ended_utc"]=now();self.active=None;self.event(p,"run_end",status=m["status"])
        write(p/"run.json",m);self.manifest(p)
        return self.data(p)
    def discard(self,d):
        p=self.path(d["id"]);c=self.current(p)
        if p.name!=self.active or not c or (d.get("repeat"),d.get("position"))!=(c["repeat"],c["position"]) or "sample" not in c["step"]: raise ValueError("Geen overeenkomende actieve audiostap")
        reason=text(d,"reason",2000)
        if not reason: raise ValueError("Geef een reden voor heropname")
        self.event(p,"capture_discarded",repeat=c["repeat"],step_id=c["step"]["step_id"],reason=reason,recording_ms=d.get("recording_ms"))
        self.manifest(p)
        return {"ok":True}
    def abort(self,id):
        if id!=self.active: raise ValueError("Geen actieve run")
        p=self.path(id);m=read(p/"run.json");m.update(status="aborted",ended_utc=now());write(p/"run.json",m);self.active=None
        self.event(p,"run_end",status="aborted");self.manifest(p);return self.data(p)
    def runs(self):
        out=[]
        for p in self.output.iterdir():
            if p.is_symlink() or not p.is_dir(): continue
            try: 
                m=read(p/"run.json");out.append(dict(name=p.name,**m))
            except (OSError,ValueError): continue
        return sorted(out,key=lambda r:r.get("started_utc",""),reverse=True)

class Handler(BaseHTTPRequestHandler):
    server_version="PETRA-Local"
    def log_message(self,*a): pass
    def valid_host(self):
        return self.headers.get("Host","").lower() in (f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}")
    def send(self,data,typ="application/json",status=200):
        if not isinstance(data,bytes): data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status);self.send_header("Content-Type",typ);self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; media-src 'self' blob:; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Permissions-Policy","microphone=(self), camera=()");self.send_header("Referrer-Policy","no-referrer")
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if not self.valid_host(): return self.send({"error":"Ongeldige host"},status=403)
        a=self.server.app;u=urlsplit(self.path);q=parse_qs(u.query)
        def get(k): return q.get(k,[""])[0]
        try:
            with a.lock:
                if u.path=="/": return self.send((Path(__file__).parent/"web/index.html").read_bytes(),"text/html; charset=utf-8")
                if u.path=="/petra.webp": return self.send((Path(__file__).parent/"web/petra.webp").read_bytes(),"image/webp")
                if u.path in ("/app.js","/style.css"):
                    return self.send((Path(__file__).parent/"web"/u.path[1:]).read_bytes(),"text/javascript; charset=utf-8" if u.path.endswith("js") else "text/css; charset=utf-8")
                if u.path=="/api/init": return self.send(dict(csrf=a.csrf,languages=LANGS,active=a.active,scenarios=a.scenarios(),runs=a.runs(),root=str(a.root),output=str(a.output),version=VERSION))
                if u.path=="/api/preflight":
                    s,clips,err=a.preflight(get("file"),get("language"));return self.send(dict(ok=not err,errors=err,clips={k:v.name for k,v in clips.items()}))
                if u.path=="/api/runs": return self.send(a.runs())
                if u.path=="/api/run": return self.send(a.data(a.path(get("id"))))
                if u.path=="/api/audio":
                    p=a.path(get("id"));f=inside(p,get("file"))
                    allowed={".wav":"audio/wav",".mp3":"audio/mpeg",".webm":"audio/webm",".ogg":"audio/ogg",".m4a":"audio/mp4"}
                    if not f.is_relative_to((p/"audio").resolve()) or f.suffix not in allowed or not f.is_file() or f.stat().st_size>MAX_AUDIO: raise ValueError("Audio ontbreekt")
                    return self.send(f.read_bytes(),allowed[f.suffix])
                return self.send({"error":"Niet gevonden"},status=404)
        except (ValueError,KeyError,TypeError,OSError) as e: return self.send({"error":str(e)},status=400)
    def do_POST(self):
        a=self.server.app
        if not self.valid_host() or not secrets.compare_digest(self.headers.get("X-PETRA-CSRF",""),a.csrf): return self.send({"error":"Niet toegestaan"},status=403)
        origin=self.headers.get("Origin")
        if origin and origin!="http://"+self.headers["Host"]: return self.send({"error":"Onjuiste origin"},status=403)
        u=urlsplit(self.path)
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=MAX_AUDIO+65540: raise ValueError("Ongeldige verzoekgrootte")
            if u.path=="/api/capture":
                media=self.headers.get("Content-Type","").split(";")[0]
                payload=self.rfile.read(n)
                if len(payload)!=n or n<5: raise ValueError("Onvolledige opname")
                length=int.from_bytes(payload[:4],"big")
                if not 0<length<=65536 or length>=n-4: raise ValueError("Ongeldige opnamemetadata")
                d=json.loads(payload[4:4+length]);blob=payload[4+length:]
            else:
                if n>65536: raise ValueError("Verzoek te groot")
                d=json.loads(self.rfile.read(n));blob=media=None
            with a.lock:
                if u.path=="/api/start": result=a.start(d)
                elif u.path in ("/api/action","/api/capture"): result=a.add(d["id"],d,blob,media)
                elif u.path=="/api/abort": result=a.abort(d["id"])
                elif u.path=="/api/discard": result=a.discard(d)
                else: return self.send({"error":"Niet gevonden"},status=404)
                return self.send(result)
        except (ValueError,KeyError,TypeError,OSError) as e: return self.send({"error":str(e)},status=400)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parent.parent);parser.add_argument("--output",type=Path);parser.add_argument("--port",type=int,default=8766);parser.add_argument("--no-browser",action="store_true");args=parser.parse_args()
    app=Local(args.root,args.output or args.root/"local-runs")
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler);server.app=app
    url=f"http://127.0.0.1:{server.server_port}/";print("PETRA Local "+VERSION+" — "+url,flush=True)
    if not args.no_browser: webbrowser.open(url)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__=="__main__": main()
