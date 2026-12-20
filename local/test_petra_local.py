import hashlib, http.client, json, shutil, tempfile, threading, unittest, wave
from pathlib import Path
from petra_local import Local, Handler, ThreadingHTTPServer

BASE=Path(__file__).parent
WEBM=b"\x1aE\xdf\xa3"+b"test-fixture" # synthetic signature fixture, not playable audio

class LocalTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.a=Local(BASE.parent,Path(self.temp.name))
    def tearDown(self): self.temp.cleanup()
    def start(self,repeat=1):
        return self.a.start(dict(file="PT-002-Onboarding.json",language="nl",repeat=repeat,timeout=30,product="Testtoy"))
    def test_languages(self):
        # Create synthetic test fixtures instead of requiring unpublished older audio.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"scenarios").mkdir()
            shutil.copyfile(BASE.parent/"scenarios/PT-001-Memory.json",root/"scenarios/PT-001-Memory.json")
            fixture=Local(root,root/"runs")
            for lang in ("nl","de","en"):
                folder=root/"audiolibrary"/lang;folder.mkdir(parents=True)
                for key in ("intro","name"):
                    with wave.open(str(folder/(key+".wav")),"wb") as w:
                        w.setparams((1,2,16000,0,"NONE","not compressed"));w.writeframes(bytes(320))
                s,clips,errors=fixture.preflight("PT-001-Memory.json",lang)
                self.assertFalse(errors);self.assertEqual(len(clips),4)
                self.assertTrue(all(x.parent.name==lang for x in clips.values()))
        self.assertFalse(self.a.preflight("PT-002-Onboarding.json","nl")[2])
        for lang in ("de","en"):
            self.assertEqual(len(self.a.preflight("PT-002-Onboarding.json",lang)[2]),5)
    def test_five_repetitions_manifest(self):
        d=self.start(5);p=self.a.path(d["name"])
        self.assertIsNone(d["run"]["model"]);self.assertEqual(d["run"]["model_source"],"unknown")
        for rep in range(1,6):
            d=self.a.add(d["name"],dict(repeat=rep,position=1,confirmation="fresh conversation"))
            for pos in range(2,7):
                d=self.a.add(d["name"],dict(repeat=rep,position=pos,recording_ms=3000,stop="manual",outcome="response",reply="antwoord "+str(rep)),WEBM,"audio/webm")
        self.assertEqual(len(d["results"]),30);self.assertIsNone(d["current"]);self.assertEqual(d["run"]["status"],"completed")
        manifest=json.loads((p/"manifest.json").read_text())
        for f in manifest["files"]:
            b=(p/f["path"]).read_bytes();self.assertEqual(f["sha256"],hashlib.sha256(b).hexdigest());self.assertEqual(f["bytes"],len(b))
        self.assertEqual(len(list((p/"audio").glob("*.webm"))),25)
        self.assertEqual(len((p/"transcript.jsonl").read_text().splitlines()),25)
    def test_block_resume_abort(self):
        d=self.start();id=d["name"]
        with self.assertRaises(ValueError): self.start()
        self.a.add(id,dict(repeat=1,position=1,confirmation="Cannot reset",blocked=True))
        self.assertEqual(self.a.data(self.a.path(id))["run"]["status"],"blocked")
        d=self.start();self.a.abort(d["name"])
        self.assertEqual(self.a.data(self.a.path(d["name"]))["run"]["status"],"aborted")
        d=self.start();b=Local(BASE.parent,self.a.output)
        self.assertEqual(b.data(b.path(d["name"]))["run"]["status"],"interrupted")
    def test_invalid_upload_and_wrong_step(self):
        d=self.start();id=d["name"]
        with self.assertRaises(ValueError): self.a.add(id,dict(repeat=1,position=2,confirmation="oops"))
        self.a.add(id,dict(repeat=1,position=1,confirmation="ready"))
        m=dict(repeat=1,position=2,recording_ms=2000,stop="timeout",outcome="no_response")
        with self.assertRaises(ValueError): self.a.add(id,m,b"<script>","audio/webm")
        with self.assertRaises(ValueError): self.a.add(id,dict(m,reply="contradiction"),WEBM,"audio/webm")
        self.assertEqual(len(self.a.data(self.a.path(id))["results"]),1)
        self.a.add(id,m,WEBM,"audio/webm")
        with self.assertRaises(ValueError): self.a.add(id,m,WEBM,"audio/webm")
        with self.assertRaises(ValueError): self.a.path("../escape")
    def test_http(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler);server.app=self.a
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        def req(method,path,body=None,headers=None):
            c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5);c.request(method,path,body,headers or {});r=c.getresponse();out=(r.status,r.read());c.close();return out
        try:
            self.assertEqual(req("GET","/")[0],200)
            self.assertEqual(req("GET","/app.js")[0],200)
            self.assertEqual(req("GET","/petra.webp"),(200,(BASE/"web/petra.webp").read_bytes()))
            self.assertEqual(req("GET","/api/init",headers={"Host":"evil.example"})[0],403)
            status,b=req("GET","/api/init");self.assertEqual(status,200);csrf=json.loads(b)["csrf"]
            h={"X-PETRA-CSRF":csrf,"Content-Type":"application/json"}
            data=json.dumps(dict(file="PT-002-Onboarding.json",language="nl",repeat=1,timeout=30,product="Test",model="Example LLM"))
            self.assertEqual(req("POST","/api/start",data)[0],403)
            self.assertEqual(req("POST","/api/start",data,dict(h,Origin="https://evil.example"))[0],403)
            status,b=req("POST","/api/start",data,h);self.assertEqual(status,200);d=json.loads(b);id=d["name"]
            self.assertEqual(d["run"]["model"],"Example LLM");self.assertIn("operator-declared",d["run"]["model_source"]);self.assertNotIn("firmware",d["run"])
            self.assertEqual(req("POST","/api/action",json.dumps(dict(id=id,repeat=1,position=1,confirmation="ready")),h)[0],200)
            meta=json.dumps(dict(id=id,repeat=1,position=2,recording_ms=2500,stop="manual",outcome="response",reply="Hallo Petra — voilà")).encode()
            payload=len(meta).to_bytes(4,"big")+meta+WEBM
            status,b=req("POST","/api/capture",payload,dict(h,**{"Content-Type":"audio/webm"}));self.assertEqual(status,200,b)
            result=json.loads(b)["results"][1]
            self.assertEqual(result["reply"],"Hallo Petra — voilà")
            self.assertEqual(req("GET","/api/audio?id="+id+"&file="+result["capture_file"]),(200,WEBM))
            self.assertEqual(req("GET","/api/audio?id="+id+"&file=run.json")[0],400)
            self.assertEqual(req("GET","/api/audio?id="+id+"&file=../../etc/passwd")[0],400)
        finally: server.shutdown();server.server_close();t.join()

if __name__=="__main__": unittest.main()
