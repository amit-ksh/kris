/* Everything from the computer is put on the page as text, never as markup. */
(() => {
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const post = (path, data) => fetch(path, {method: "POST", headers: {"Content-Type": "application/json", "X-Kris": "1"}, body: JSON.stringify(data || {})});
  const WORDS = {working: "Working", waiting: "Needs you", done: "Done", failed: "Problem", stopped: "Stopped"};
  const cards = new Map();
  let paired = true;

  function button(label, cls, go) { const b = el("button", cls, label); b.type = "button"; b.onclick = () => { b.disabled = true; go().finally(() => { b.disabled = false; refresh(); }); }; return b; }
  function line(placeholder, label, go) {
    const f = el("form", "row"), i = el("input"), b = el("button", "", label);
    i.placeholder = placeholder; i.autocomplete = "off"; i.setAttribute("aria-label", placeholder);
    f.append(i, b);
    f.onsubmit = e => { e.preventDefault(); const v = i.value.trim(); if (!v) return; i.value = ""; go(v).finally(refresh); };
    return f;
  }

  /* a card is rebuilt only when it changes, so your typing and taps are not lost */
  function card(job) {
    const key = JSON.stringify(job);
    let box = cards.get(job.job);
    if (box && box.dataset.key === key) return box;
    const fresh = el("article", "job " + job.status);
    fresh.dataset.key = key;
    const head = el("div", "head");
    head.append(el("b", "", job.name), el("span", "state", WORDS[job.status] || job.status));
    fresh.append(head, el("p", "task", job.task), el("p", "step", job.status === "working" ? job.step : job.status === "waiting" ? "" : job.summary));
    const c = job.card;
    if (c && c.type === "approval") {
      const ask = el("div", "ask");
      ask.append(el("h2", "", c.title));
      (c.detail || []).forEach(d => ask.append(el("p", "detail", d)));
      const two = el("div", "row");
      two.append(button("Refuse", "", () => post("/reply", {job: job.job, id: c.id, value: false})));
      if (c.local) ask.append(el("p", "detail", "A command can only be approved on your computer."));
      else two.append(button("Approve", "primary", () => post("/reply", {job: job.job, id: c.id, value: true})));
      ask.append(two);
      fresh.append(ask);
    } else if (c) {
      const ask = el("div", "ask");
      ask.append(el("h2", "", c.text), line("Your answer", "Reply", v => post("/reply", {job: job.job, id: c.id, value: v})));
      fresh.append(ask);
    }
    if (job.status === "working" || job.status === "waiting") {
      fresh.append(line("Correct or add something", "Note", v => post("/note", {job: job.job, text: v})),
                   button("Stop", "danger", () => post("/stop", {job: job.job})));
    }
    if (box) box.replaceWith(fresh);
    cards.set(job.job, fresh);
    return fresh;
  }

  function show(state) {
    const jobs = state.jobs || [], list = $("jobs");
    for (const [number, box] of cards) if (!jobs.some(j => j.job === number)) { box.remove(); cards.delete(number); }
    jobs.forEach(j => { const box = card(j); if (box.parentNode !== list) list.append(box); });
    const waiting = $("queued");
    waiting.replaceChildren();
    if ((state.queued || []).length) { waiting.append(el("h2", "", "Waiting for a free clone")); state.queued.forEach(t => waiting.append(el("p", "task", t))); }
    $("stopall").hidden = !jobs.some(j => j.status === "working" || j.status === "waiting") && !(state.queued || []).length;
  }

  function mode(isPaired) { paired = isPaired; $("pair").hidden = isPaired; $("app").hidden = !isPaired; }

  async function refresh() {
    try {
      const reply = await fetch("/state", {cache: "no-store"});
      if (reply.status === 401) { mode(false); $("link").textContent = "Not paired"; return; }
      if (!reply.ok) throw new Error();
      mode(true);
      show(await reply.json());
      $("link").textContent = "Connected";
    } catch (e) {
      $("link").textContent = "Cannot reach your computer";
    }
  }

  $("pair").onsubmit = async e => {
    e.preventDefault();
    $("pairbad").textContent = "";
    const reply = await post("/pair", {code: $("code").value.trim()});
    if (!reply.ok) { $("pairbad").textContent = (await reply.json()).error; return; }
    $("code").value = "";
    refresh();
  };
  $("add").onsubmit = async e => {
    e.preventDefault();
    const task = $("task").value.trim();
    if (!task) return;
    $("task").value = "";
    const result = await (await post("/task", {task})).json();
    $("said").textContent = result.message || "";
    refresh();
  };
  $("stopall").onclick = () => post("/stop_all").then(refresh);
  refresh();
  setInterval(() => { if (!document.hidden && paired) refresh(); }, 1500);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
})();
