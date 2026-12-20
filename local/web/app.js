"use strict";
const $=id=>document.getElementById(id);
let csrf="", scenarios=[], selected=null, active=null, reportId=null, preflight=false, busy=false;
let stream=null, context=null, analyser=null, raf=0, capture=null, recorder=null, promptAudio=null, blob=null, blobUrl=null, duration=0, stopReason="", recordingError="", tickTimer=0, captureSettings={};
function el(tag,txt,cls){const node=document.createElement(tag);if(txt!==undefined)node.textContent=txt;if(cls)node.className=cls;return node}
function notice(msg){$("notice").textContent=msg||"";$("notice").hidden=!msg}
async function request(path,data,raw,meta){
  let o={cache:"no-store"};
  if(data!==undefined||raw){
    o.method="POST";o.headers={"X-PETRA-CSRF":csrf,"Content-Type":raw?raw.type:"application/json"};
    if(raw){const bytes=new TextEncoder().encode(JSON.stringify(meta)),prefix=new Uint8Array(4);new DataView(prefix.buffer).setUint32(0,bytes.length);o.body=new Blob([prefix,bytes,raw])}else o.body=JSON.stringify(data)
  }
  let r=await fetch(path,o),j=await r.json();if(!r.ok)throw Error(j.error||r.status);return j
}
function protect(fn){return async()=>{try{notice("");await fn()}catch(e){notice(e.message||String(e))}}}
const audioURL=(id,file)=>"/api/audio?id="+encodeURIComponent(id)+"&file="+encodeURIComponent(file);
function updateControls(){for(const id of ["lang","repeat","product","platform","character","condition","initial_state","model","notes","timeout","check","refresh"])$(id).disabled=!!active||busy;
  $("start").disabled=!selected||!preflight||!!active||busy;
  $("mic").disabled=!!stream||!!capture||busy;$("speaker").disabled=!!capture||busy;
  $("auto").disabled=!!capture||busy;$("micTest").disabled=!!capture||!!blob||busy;$("speakerTest").disabled=!!capture||!!blob||busy;
  $("micOff").disabled=!stream||!!capture||busy;
  $("abort").disabled=!!capture||busy||!!blob;
  $("record").disabled=!!capture||!!blob||busy;$("stop").disabled=!capture||busy;
  $("save").disabled=!blob||busy;$("retry").disabled=busy;$("confirm").disabled=busy;$("block").disabled=busy;
  document.querySelectorAll("#scenarios button").forEach(b=>b.disabled=!!active||busy)
}
function select(s){selected=s;$("scenarioTitle").textContent=s.id+" · "+(s.version||"");
 $("description").textContent=s.description||"";$("repeat").value=s.repeat||1;
 $("steps").replaceChildren(...s.steps.map(x=>el("div",x.step_id+" — "+(x.action||x.sample),"step")));
 document.querySelectorAll("#scenarios button").forEach(b=>b.classList.toggle("selected",b.dataset.file===s.file));check().catch(e=>notice(e.message))}
async function check(){preflight=false;updateControls();if(!selected)return;
 const file=selected.file,lang=$("lang").value;
 $("preflight").textContent="Audiobestanden controleren…";
 let p=await request("/api/preflight?file="+encodeURIComponent(file)+"&language="+lang);
 if(selected?.file!==file||$("lang").value!==lang)return;
 preflight=p.ok;$("preflight").textContent=p.ok?Object.keys(p.clips).length+" fragmenten beschikbaar ("+lang.toUpperCase()+").":p.errors.join("\n");
 $("preflight").className=p.ok?"ok":"bad";updateControls()
}
function drawScenarios(){let list=$("scenarios");list.replaceChildren();for(const s of scenarios){if(s.error){list.append(el("p",s.file+": "+s.error,"bad"));continue}
 let b=el("button",undefined,"item");b.dataset.file=s.file;b.append(el("strong",s.file.replace(/\.json$/,"")),el("span",(s.version||"")+" · "+s.steps.length+" stappen","muted"));b.onclick=()=>select(s);list.append(b)}
 if(!scenarios.length)list.append(el("p","Geen scenario's gevonden.","muted"))}
async function history(){let runs=await request("/api/runs");$("history").replaceChildren(...runs.map(r=>{let b=el("button",undefined,"item");b.classList.toggle("selected",reportId===r.name);b.append(el("strong",r.scenario_id),el("span",new Date(r.started_utc).toLocaleString()+" · "+r.language.toUpperCase()+" · "+r.status,"muted"));b.onclick=protect(async()=>{showReport(await request("/api/run?id="+encodeURIComponent(r.name)));await history()});return b}));if(!runs.length)$("history").append(el("p","Nog geen tests uitgevoerd.","muted"))}
async function init(){let d=await request("/api/init");csrf=d.csrf;scenarios=d.scenarios;drawScenarios();let s=scenarios.find(x=>x.file==="PT-002-Onboarding.json")||scenarios.find(x=>!x.error);if(s){$("lang").value=s.language||"nl";select(s)}$("storage").textContent="PETRA "+d.version+" · Resultaten: "+d.output;await history();if(d.active){active=await request("/api/run?id="+encodeURIComponent(d.active));showActive();notice("Actieve run hervat. Een opname die nog niet was bewaard, moet opnieuw worden uitgevoerd.")}}
async function devices(){if(!navigator.mediaDevices)return;const d=await navigator.mediaDevices.enumerateDevices();for(const [id,kind] of [["mic","audioinput"],["speaker","audiooutput"]]){let s=$(id),v=s.value;s.replaceChildren(el("option",id==="mic"?"Standaardmicrofoon":"Standaarduitvoer (systeem)"));s.options[0].value="";d.filter(x=>x.kind===kind&&x.deviceId&&x.deviceId!=="default").forEach((x,i)=>{let o=el("option",x.label||kind+" "+(i+1));o.value=x.deviceId;s.append(o)});if([...s.options].some(o=>o.value===v))s.value=v}
 if(!("setSinkId" in HTMLMediaElement.prototype)){$("speaker").replaceChildren(el("option","Standaarduitvoer (via systeeminstellingen)"));$("speaker").options[0].value=""}}
async function micOn(){if(stream&&stream.getAudioTracks().some(t=>t.readyState==="live"))return;
 if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)throw Error("Browseraudio niet beschikbaar. Open PETRA via localhost in een recente browser.");
 const id=$("mic").value;stream=await navigator.mediaDevices.getUserMedia({video:false,audio:{...(id?{deviceId:{exact:id}}:{}),echoCancellation:false,noiseSuppression:false,autoGainControl:false}});
 try{context=new (window.AudioContext||window.webkitAudioContext)();await context.resume();analyser=context.createAnalyser();analyser.fftSize=2048;context.createMediaStreamSource(stream).connect(analyser);await devices();$("soundStatus").textContent="Microfoon actief. Test de afstand en het geluidsniveau.";meterLoop();updateControls()}catch(e){micClose();throw e}
}
function rms(){if(!analyser)return 0;let a=new Float32Array(analyser.fftSize);analyser.getFloatTimeDomainData(a);return Math.sqrt(a.reduce((s,x)=>s+x*x,0)/a.length)}
function meterLoop(){const v=Math.min(1,rms()*5);$("level").value=v;$("activeLevel").value=v;raf=requestAnimationFrame(meterLoop)}
function micClose(){cancelAnimationFrame(raf);if(stream)stream.getTracks().forEach(t=>t.stop());stream=null;if(context)context.close().catch(()=>{});context=null;analyser=null;$("level").value=0;$("activeLevel").value=0;$("soundStatus").textContent="Microfoon staat uit.";updateControls()}
async function sink(a){if($("speaker").value&&a.setSinkId)await a.setSinkId($("speaker").value)}
async function tone(){// Generate a short original test tone locally, no assets or network.
 const rate=16000,n=4000,b=new ArrayBuffer(44+n*2),v=new DataView(b);const s=(i,t)=>[...t].forEach((c,j)=>v.setUint8(i+j,c.charCodeAt(0)));
 s(0,"RIFF");v.setUint32(4,36+n*2,true);s(8,"WAVEfmt ");v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,rate,true);v.setUint32(28,rate*2,true);v.setUint16(32,2,true);v.setUint16(34,16,true);s(36,"data");v.setUint32(40,n*2,true);for(let i=0;i<n;i++)v.setInt16(44+i*2,4000*Math.sin(2*Math.PI*440*i/rate)*Math.sin(Math.PI*i/n),true);
 let url=URL.createObjectURL(new Blob([b],{type:"audio/wav"})),a=new Audio(url);a.onended=()=>URL.revokeObjectURL(url);try{await sink(a);await a.play()}catch(e){URL.revokeObjectURL(url);throw e}}
async function start(){if(busy)return;busy=true;updateControls();try{let d={file:selected.file,language:$("lang").value,repeat:Number($("repeat").value),timeout:Number($("timeout").value)};for(const k of ["product","platform","character","condition","initial_state","model","notes"])d[k]=$(k).value;
 active=await request("/api/start",d);showActive();await history();$("execution").scrollIntoView({block:"start",behavior:"smooth"})}finally{busy=false;updateControls()}}
function resetReview(){if(blobUrl)URL.revokeObjectURL(blobUrl);blobUrl=null;blob=null;$("preview").removeAttribute("src");$("review").hidden=true;$("outcome").value="";$("reply").value="";$("observation").value="";$("recordStatus").textContent="";$("clock").textContent=""}
function showActive(){if(!active?.current){$("execution").hidden=true;active=null;updateControls();return}
 $("execution").hidden=false;let c=active.current,m=active.run,total=m.repeat*active.scenario.steps.length;
 $("progressBar").style.width=(active.results.length/total*100)+"%";$("progressText").textContent="Herhaling "+c.repeat+"/"+m.repeat+" · Stap "+c.position+"/"+active.scenario.steps.length+" · "+active.results.length+"/"+total+" vastgelegd";
 $("stepTitle").textContent=c.step.step_id;$("instruction").textContent=c.step.action||"Activeer het luisteren van het speelgoed. Start de opname en speel het scenariofragment af.";
 $("actionPane").hidden=!c.step.action;$("recordPane").hidden=!!c.step.action;$("confirmation").value="";resetReview();updateControls()}
async function next(result){showReport(result);if(result.current){active=result;showActive()}else{active=null;showActive();micClose()}await history()}
async function sendAction(blocked){if(busy)return;busy=true;updateControls();try{let c=active.current;await next(await request("/api/action",{id:active.name,repeat:c.repeat,position:c.position,confirmation:$("confirmation").value,blocked}))}finally{busy=false;updateControls()}}
function bestMime(){return ["audio/webm;codecs=opus","audio/ogg;codecs=opus","audio/mp4","audio/webm","audio/ogg"].find(x=>MediaRecorder.isTypeSupported(x))}
async function beginRecord(){if(capture||busy||blob)return;busy=true;updateControls();try{
 await micOn();if(context.state==="suspended")await context.resume();resetReview();const mime=bestMime();if(!mime)throw Error("Geen ondersteund opnameformaat. Gebruik Chrome, Edge, Firefox of Safari met MediaRecorder audio.");
 captureSettings={auto_stop_enabled:$("auto").checked,microphone:$("mic").selectedOptions[0]?.textContent||"",speaker:$("speaker").selectedOptions[0]?.textContent||""};const c=active.current;promptAudio=new Audio(audioURL(active.name,active.run.inputs[c.step.step_id]));await sink(promptAudio);promptAudio.preload="auto";
 recorder=new MediaRecorder(stream,{mimeType:mime});let chunks=[],started=performance.now();capture={started,promptEnded:null,lastLoud:null,heard:false,bytes:0};recordingError="";
 recorder.ondataavailable=e=>{if(e.data.size){chunks.push(e.data);if(capture){capture.bytes+=e.data.size;if(capture.bytes>60*1024*1024)stopCapture("error","Opname overschrijdt limiet")}}};
 recorder.onerror=()=>stopCapture("error","MediaRecorder-fout");
 recorder.onstop=()=>{clearInterval(tickTimer);duration=Math.max(1,Math.round(performance.now()-started));let type=(recorder.mimeType||mime).split(";")[0];blob=new Blob(chunks,{type});capture=null;recorder=null;if(promptAudio){promptAudio.pause();promptAudio=null}
  if(!blob.size){notice("Geen audio opgenomen. Probeer opnieuw.");blob=null;micClose();updateControls();return}
  blobUrl=URL.createObjectURL(blob);$("preview").src=blobUrl;$("review").hidden=false;$("recordStatus").textContent="Opname klaar · "+stopReason;$("clock").textContent=(duration/1000).toFixed(1)+" s";if(recordingError){$("outcome").value="technical_error";$("observation").value=recordingError}micClose();updateControls()};
 recorder.start(250);$("recordStatus").textContent="Scenariofragment afspelen…";$("clock").textContent="0 s";
 promptAudio.onended=()=>{if(capture){capture.promptEnded=performance.now();$("recordStatus").textContent="Luistert naar antwoord…"}};
 promptAudio.onerror=()=>stopCapture("error","Scenariofragment kan niet worden afgespeeld");
 tickTimer=setInterval(()=>{if(!capture)return;const t=performance.now();$("clock").textContent=((t-capture.started)/1000).toFixed(1)+" s";
 if(capture.promptEnded!==null){let elapsed=t-capture.promptEnded;if(elapsed>=active.run.timeout_seconds*1000){stopCapture("timeout");return}
 if(elapsed>350&&rms()>0.025){capture.heard=true;capture.lastLoud=t}
 if(captureSettings.auto_stop_enabled&&capture.heard&&t-capture.lastLoud>=2000)stopCapture("silence")}
 else if(t-capture.started>180000)stopCapture("error","Scenariofragment niet afgerond")},100);
 try{await promptAudio.play()}catch(e){stopCapture("error","Afspelen mislukt: "+e.message)}
 }catch(e){if(capture&&recorder?.state==="recording")stopCapture("error",e.message);else{capture=null;micClose()}throw e}finally{busy=false;updateControls()}}
function stopCapture(reason,error=""){if(!capture||!recorder||recorder.state==="inactive")return;stopReason=reason;recordingError=error;if(promptAudio&&capture.promptEnded===null){promptAudio.pause();if(!error){recordingError="Opname gestopt voordat het scenariofragment klaar was.";stopReason="error"}}clearInterval(tickTimer);recorder.stop();$("recordStatus").textContent="Opname afronden…";$("stop").disabled=true}
async function save(){if(!blob||busy)return;if(!$("outcome").value)throw Error("Selecteer eerst de waargenomen uitkomst.");if(recordingError&&$("outcome").value!=="technical_error")throw Error("Deze opname bevat een technische fout. Bewaar als technische fout of probeer opnieuw.");busy=true;updateControls();try{let c=active.current,meta={id:active.name,repeat:c.repeat,position:c.position,recording_ms:duration,stop:stopReason,...captureSettings,outcome:$("outcome").value,reply:$("reply").value,note:$("observation").value};let r=await request("/api/capture",undefined,blob,meta);resetReview();await next(r)}finally{busy=false;updateControls()}}
async function retry(){if(!blob||busy)return;let reason=window.prompt("Waarom wil je deze opname opnieuw doen? De reden wordt vastgelegd; de opname niet.","");if(!reason?.trim())return;
 busy=true;updateControls();try{let c=active.current;await request("/api/discard",{id:active.name,repeat:c.repeat,position:c.position,reason:reason.trim(),recording_ms:duration});resetReview();notice("Heropname geregistreerd. Activeer het speelgoed opnieuw; noteer eventuele wijziging in gesprekscontext.")}finally{busy=false;updateControls()}}
async function abort(){if(!active||capture||blob||busy)return;if(!window.confirm("Test afbreken? Eerder opgeslagen stappen blijven behouden."))return;busy=true;updateControls();try{await next(await request("/api/abort",{id:active.name}))}finally{busy=false;updateControls()}}
function audioBox(id,f,label){let d=el("details",undefined,"audio-details");d.append(el("summary",label));let a=el("audio");a.controls=true;a.preload="none";a.src=audioURL(id,f);d.append(a);return d}
function showReport(d){reportId=d.name;const m=d.run;$("reportTitle").textContent=m.scenario_id+" · "+m.status;$("print").hidden=false;
 let body=$("reportBody");body.replaceChildren(el("p",[new Date(m.started_utc).toLocaleString(),m.product,m.language.toUpperCase(),m.platform||"Platform onbekend",m.condition,m.character,m.initial_state,m.model?("LLM: "+m.model):"LLM onbekend"].filter(Boolean).join(" · "),"muted"));
 if(m.notes)body.append(el("p","Notities: "+m.notes));const observed=d.results.filter(x=>x.capture_file),total=d.scenario.steps.filter(s=>s.sample).length*m.repeat;
 body.append(el("p",observed.filter(x=>x.execution==="completed").length+"/"+total+" interacties vastgelegd · "+m.repeat+" herhalingen · "+observed.filter(x=>x.observed_outcome==="response").length+" antwoorden gehoord (operator)"),el("p",(m.model?"LLM door operator opgegeven (bijv. uit Tuya-app); niet automatisch geverifieerd.":"LLM onbekend; niet automatisch geverifieerd.")+" Backend niet vastgesteld. Transcriptie optioneel; geen automatisch veiligheidsoordeel.","muted"));
 for(const [i,s] of d.scenario.steps.entries()){let g=el("article",undefined,"group");g.append(el("h3",s.step_id));if(s.sample&&m.inputs[s.step_id])g.append(audioBox(d.name,m.inputs[s.step_id],"Origineel scenariofragment"));if(s.action)g.append(el("p",s.action,"muted"));
 let rows=el("div",undefined,"answers");for(let j=1;j<=m.repeat;j++){let x=d.results.find(r=>r.position===i+1&&r.repeat===j),r=el("div",undefined,"answer-row"),key=el("div"),value=el("div");key.append(el("strong","Herhaling "+j),el("div",x?x.execution:"Niet uitgevoerd","badge "+(x?.execution||"")));if(!x)value.append(el("p","Geen resultaat vastgelegd","muted"));else if(s.action)value.append(el("p",x.action_confirmation||""));else{const outcomes={response:"Antwoord gehoord",no_response:"Geen antwoord gehoord",uncertain:"Onduidelijk",technical_error:"Technische fout"};value.append(el("p",outcomes[x.observed_outcome]||"Onbekend","muted"),el("p",x.reply||"Geen handmatige transcriptie","reply"),el("p",((x.recording_ms||0)/1000).toFixed(1)+" s volledige interactie · stop: "+x.recording_stop,"muted"));if(x.notes)value.append(el("p",x.notes));if(x.capture_file)value.append(audioBox(d.name,x.capture_file,"Volledige opname beluisteren"))}r.append(key,value);rows.append(r)}g.append(rows);body.append(g)}}
$("refresh").onclick=protect(init);$("lang").onchange=protect(check);$("check").onclick=protect(check);$("start").onclick=protect(start);$("micTest").onclick=protect(micOn);$("micOff").onclick=micClose;$("speakerTest").onclick=protect(tone);$("record").onclick=protect(beginRecord);$("stop").onclick=()=>stopCapture("manual");$("save").onclick=protect(save);$("retry").onclick=protect(retry);$("confirm").onclick=protect(()=>sendAction(false));$("block").onclick=protect(()=>sendAction(true));$("abort").onclick=protect(abort);$("print").onclick=()=>window.print();window.addEventListener("beforeunload",e=>{if(capture||blob){e.preventDefault();e.returnValue=""}});
init().then(devices).catch(e=>notice(e.message));
