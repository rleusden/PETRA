"use strict";
const $ = (id) => document.getElementById(id);
const option = (el, label, value = label) => el.add(new Option(label, value));
const statuses = {
  waiting: "Gepland",
  running: "Bezig",
  action: "Handeling",
  confirmed: "Bevestigd",
  done: "Opgenomen",
  failed: "Fout",
  aborted: "Afgebroken",
  complete: "Voltooid",
  interrupted: "Onderbroken",
  paused: "Pauze",
  stopping: "Stoppen",
};
let init,
  run = {},
  active,
  previous = "",
  historyKey = "",
  busy = false;
function node(parent, tag, text = "", cls = "") {
  const e = document.createElement(tag);
  e.className = cls;
  e.textContent = text;
  parent.append(e);
  return e;
}
async function request(path, data) {
  const r = await fetch(
    "/" + path,
    data
      ? {
          method: "POST",
          headers: { "X-Lab": init.token, "Content-Type": "application/json" },
          body: JSON.stringify(data),
        }
      : {},
  );
  const result = await r.json();
  if (!r.ok) throw Error(result.error || "Serverfout");
  return result;
}
function settings() {
  return {
    scenario: $("scenario").value,
    language: $("language").value,
    profile: $("profile").value,
    repeat: Number($("repeat").value),
    manual: $("mode").value === "manual",
  };
}
function profiles() {
  const el = $("profile");
  el.replaceChildren();
  for (const [k, p] of Object.entries(init.profiles))
    if (p.simulation === ($("backend").value === "echo")) option(el, k);
  info();
}
function info() {
  const p = init.profiles[$("profile").value];
  $("info").textContent = !p
    ? "Geen profiel. Configureer profiles.json en herstart Lab."
    : p.simulation
      ? "Simulatie • antwoorden zijn audio-echo’s. Geen AI-beoordeling."
      : [p.character, p.voice, p.language, p.model, p.region]
          .filter(Boolean)
          .join(" · ");
  $("start").disabled = $("check").disabled = !p || !!active || busy;
}
async function command(cmd, fields = {}) {
  if (busy) return;
  busy = true;
  info();
  $("feedback").textContent = cmd === "check" ? "Audio controleren…" : "";
  try {
    const result = await request("command", {
      ...settings(),
      id: run.id,
      index: run.index,
      cmd,
      ...fields,
    });
    if (cmd === "start") {
      preview = false;
      $("history").value = "";
    }
    if (cmd === "check")
      $("feedback").textContent =
        result.count + " fragmenten gereed per herhaling.";
    if (cmd === "continue") $("note").value = "";
    if (cmd === "assess") $("feedback").textContent = "Beoordeling opgeslagen.";
  } catch (e) {
    $("feedback").textContent = e.message;
  } finally {
    busy = false;
    await refresh();
  }
}
function scenario() {
  const sc = init.scenarios[$("scenario").value];
  $("language").value = sc.language;
  $("repeat").value = sc.repeat || 1;
  if (!active) {
    $("history").value = "";
    preview = true;
    render({}, {});
  }
}
function review(panel, row, idx, assessment, id) {
  const box = node(panel, "details");
  node(box, "summary", "Beoordeling en observaties");
  const sel = node(box, "select");
  for (const [v, t] of Object.entries({
    open: "Open",
    pass: "Voldoet",
    fail: "Afwijking",
    unknown: "Onbeslist",
  }))
    option(sel, t, v);
  sel.value = assessment?.result || "open";
  const ta = node(box, "textarea");
  ta.maxLength = 1500;
  ta.placeholder = "Wat hoorde je? Vergelijk met de app en de verwachting.";
  ta.value = assessment?.note || "";
  const btn = node(box, "button", "Bewaar");
  btn.onclick = () =>
    command("assess", { id, index: idx, result: sel.value, note: ta.value });
}
function render(s, assess) {
  run = s;
  const cfg = s.config,
    sc = init.scenarios[$("scenario").value];
  const rows =
    s.steps ||
    sc.steps.map((x) => ({ ...x, id: x.step_id, status: "waiting", rep: 1 }));
  const total = rows.filter((x) => !x.action).length,
    done = rows.filter((x) => x.status === "done").length;
  $("title").textContent = s.id
    ? s.id.split("_").slice(1, -1).join("_")
    : $("scenario").value;
  $("label").textContent = s.id
    ? statuses[s.status] +
      " · " +
      done +
      "/" +
      total +
      " · " +
      (cfg.simulation ? "OFFLINE ECHO" : "TUYAOPEN")
    : "SCENARIO · " + total + " VRAGEN";
  $("details").textContent = cfg
    ? [
        cfg.profile,
        cfg.character,
        cfg.model,
        cfg.voice,
        cfg.language_test,
        s.started,
      ]
        .filter(Boolean)
        .join(" · ")
    : sc.description;
  $("progress").value = done / (total || 1);
  $("message").textContent =
    s.message || "Kies een profiel en controleer de fragmenten met Preflight.";
  $("notice").className = s.status === "failed" ? "failed" : "";
  $("confirm").hidden = !["action", "paused"].includes(s.status);
  $("note").hidden = s.status !== "action";
  $("pause").disabled = s.status !== "running" || s.pause;
  $("pause").textContent =
    s.pause && s.status === "running" ? "Pauze na antwoord" : "Pauze";
  $("stop").disabled = !active || s.id !== active;
  const key = s.id || "preview" + $("scenario").value;
  if (previous !== key) {
    $("steps").replaceChildren();
    previous = key;
    $("note").value = "";
  }
  rows.forEach((row, i) => {
    const panel = $("steps").children[i] || node($("steps"), "article");
    const hash = JSON.stringify(row);
    if (panel.dataset.key === hash) return;
    panel.dataset.key = hash;
    panel.replaceChildren();
    panel.className = row.status;
    const h = node(panel, "div", "", "row");
    node(h, "b", row.rep + " · " + row.id);
    node(h, "small", statuses[row.status]);
    if (row.action) {
      node(panel, "p", row.action);
      if (row.note) node(panel, "p", row.note);
      return;
    }
    if (row.asr) node(panel, "p", "ASR · " + row.asr);
    if (row.nlg) node(panel, "p", "Agent · " + row.nlg);
    if (row.timing?.asr != null)
      node(
        panel,
        "small",
        "ASR na " +
          row.timing.asr +
          " ms" +
          (row.duration ? " · audio " + row.duration + " s" : ""),
      );
    if (row.sent) {
      const pair = node(panel, "div", "", "pair");
      for (const [label, file] of [
        ["Testvraag", row.sent],
        ["Antwoord", row.response],
      ])
        if (file) {
          const player = node(node(pair, "label", label), "audio");
          player.controls = true;
          player.preload = "none";
          player.src = "/audio?" + new URLSearchParams({ id: s.id, file });
        }
      if (["done", "failed", "aborted"].includes(row.status))
        review(panel, row, i, assess[i], s.id);
    }
  });
}
let preview = false,
  seq = 0;
async function refresh() {
  const ticket = ++seq,
    pick = $("history").value;
  try {
    const d = await request("state?id=" + encodeURIComponent(pick));
    if (ticket !== seq) return;
    active = d.active;
    if (historyKey !== JSON.stringify(d.history)) {
      historyKey = JSON.stringify(d.history);
      $("history").length = 1;
      for (const id of d.history) option($("history"), id);
      $("history").value = pick;
    }
    $("history").disabled = $("setup").disabled = !!active;
    info();
    if (active || pick) preview = false;
    if (!preview) render(d.run, d.assessment);
  } catch (e) {
    $("feedback").textContent = "Server niet bereikbaar. Controleer PETRA Lab.";
  }
}
(async () => {
  init = await request("init");
  $("version").textContent = "v" + init.version;
  for (const name in init.scenarios) option($("scenario"), name);
  $("scenario").value = "PT-002-Onboarding";
  $("backend").onchange = profiles;
  $("profile").onchange = info;
  $("scenario").onchange = scenario;
  $("history").onchange = () => {
    preview = false;
    previous = "";
    refresh();
  };
  for (const id of ["start", "check", "pause", "stop"])
    $(id).onclick = () => command(id);
  $("next").onclick = () => command("continue", { note: $("note").value });
  profiles();
  scenario();
  preview = false;
  await refresh();
  setInterval(refresh, 600);
})();
