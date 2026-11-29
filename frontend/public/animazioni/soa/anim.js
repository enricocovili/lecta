// Animazioni passo-passo: algoritmo del banchiere (safety e richiesta) e rilevamento
// del deadlock con istanze multiple. Ogni scenario produce una lista di "fotogrammi"
// (snapshot dello stato) che i controlli fanno scorrere.
"use strict";

const RES = ["A", "B", "C"];
const fmt = (v) => "(" + v.join(",") + ")";
const le = (x, y) => x.every((a, j) => a <= y[j]);
const add = (x, y) => x.map((a, j) => a + y[j]);
const sub = (x, y) => x.map((a, j) => a - y[j]);
const clone = (o) => JSON.parse(JSON.stringify(o));
const T = (i) => "T" + i;

// ---------------------------------------------------------------- generazione dei passi

function frame(st, extra) {
  return Object.assign(clone(st), { eligible: [], chosen: -1, bad: {}, changed: {}, cls: "" }, extra);
}

// Safety (kind "need") o rilevamento (kind "request").
function runCheck(steps, st, order, kind) {
  const n = st.alloc.length;
  const vname = kind === "need" ? "Need" : "Request";
  st.work = st.avail.slice();
  st.finish = st.alloc.map((a) => kind === "request" && a.every((x) => x === 0));
  st.seq = [];
  st.showWork = true;
  const pre = st.finish.map((f, i) => (f ? T(i) : null)).filter(Boolean);
  steps.push(frame(st, {
    changed: { work: true },
    msg: (kind === "need" ? "Algoritmo di safety. " : "Algoritmo di rilevamento. ") +
      "Passo 1: Work = Available = " + fmt(st.work) + ", tutti i finish a falso" +
      (pre.length ? " tranne " + pre.join(", ") + " (non detiene nulla)." :
        kind === "request" ? " (ogni thread detiene qualcosa)." : "."),
  }));
  for (;;) {
    const eligible = [];
    for (let i = 0; i < n; i++) if (!st.finish[i] && le(st.vec[i], st.work)) eligible.push(i);
    if (eligible.length === 0) {
      const left = [];
      const bad = {};
      for (let i = 0; i < n; i++) {
        if (st.finish[i]) continue;
        left.push(i);
        bad[i] = st.vec[i].map((x, j) => x > st.work[j]);
      }
      if (left.length === 0) {
        steps.push(frame(st, {
          cls: "ok",
          msg: "Passo 4: tutti i finish sono veri. " +
            (kind === "need"
              ? "Lo stato è SAFE: la sequenza ⟨" + st.seq.map(T).join(", ") + "⟩ fa terminare tutti. Work = " + fmt(st.work) + ", cioè tutte le istanze."
              : "Nessun deadlock: la sequenza ⟨" + st.seq.map(T).join(", ") + "⟩ fa terminare tutti."),
        }));
        return true;
      }
      steps.push(frame(st, {
        bad, cls: "ko",
        msg: "Nessun thread rimasto ha " + vname + " ≤ Work = " + fmt(st.work) +
          " (in rosso le risorse che mancano). Passo 4: " +
          (kind === "need"
            ? "esiste un finish falso, lo stato è UNSAFE."
            : "i thread con finish falso, " + left.map(T).join(", ") + ", sono in DEADLOCK."),
      }));
      return false;
    }
    const pick = order.find((i) => eligible.includes(i));
    const chosen = pick === undefined ? eligible[0] : pick;
    const others = eligible.filter((i) => i !== chosen);
    steps.push(frame(st, {
      eligible, chosen,
      msg: "Passo 2: " + T(chosen) + " ha " + vname + " = " + fmt(st.vec[chosen]) + " ≤ Work = " + fmt(st.work) + "." +
        (others.length ? " Andrebbe bene anche " + others.map(T).join(", ") + ": la sequenza non è unica, all'algoritmo basta trovarne una." : ""),
    }));
    st.work = add(st.work, st.alloc[chosen]);
    st.finish[chosen] = true;
    st.seq.push(chosen);
    steps.push(frame(st, {
      chosen, changed: { work: true },
      msg: "Passo 3: si simula che " + T(chosen) + " termini e restituisca ciò che detiene, " +
        fmt(st.alloc[chosen]) + ": Work = " + fmt(st.work) + ", finish[" + chosen + "] = vero. Si torna al passo 2.",
    }));
  }
}

function runRequest(steps, st, t, req, order) {
  st.showWork = false;
  steps.push(frame(st, {
    chosen: t, req,
    msg: T(t) + " chiede Request = " + fmt(req) + ". Passo 1: Request ≤ Need" + t + " = " + fmt(st.vec[t]) + "?",
  }));
  if (!le(req, st.vec[t])) {
    steps.push(frame(st, { chosen: t, cls: "ko", msg: "No: " + T(t) + " ha superato il massimo dichiarato, è un errore." }));
    return;
  }
  const bad = {};
  bad.avail = req.map((x, j) => x > st.avail[j]);
  if (!le(req, st.avail)) {
    steps.push(frame(st, {
      chosen: t, bad, req, cls: "ko",
      msg: "Sì. Passo 2: Request ≤ Available = " + fmt(st.avail) + "? No (in rosso le risorse che mancano): le risorse non ci sono, " + T(t) + " attende.",
    }));
    return;
  }
  steps.push(frame(st, { chosen: t, req, msg: "Sì. Passo 2: Request ≤ Available = " + fmt(st.avail) + "? Sì, le risorse ci sono." }));
  const saved = clone(st);
  st.avail = sub(st.avail, req);
  st.alloc[t] = add(st.alloc[t], req);
  st.vec[t] = sub(st.vec[t], req);
  steps.push(frame(st, {
    chosen: t, req, changed: { avail: true, row: t },
    msg: "Passo 3: finta allocazione. Available = " + fmt(st.avail) + ", Allocation" + t + " = " +
      fmt(st.alloc[t]) + ", Need" + t + " = " + fmt(st.vec[t]) + ". Ora si esegue la safety sul nuovo stato.",
  }));
  const safe = runCheck(steps, st, order, "need");
  if (safe) {
    const fin = clone(st);
    fin.showWork = false;
    steps.push(frame(fin, { cls: "ok", msg: "Stato safe: la richiesta di " + T(t) + " è concessa e la finta allocazione diventa reale." }));
  } else {
    saved.showWork = false;
    steps.push(frame(saved, {
      chosen: t, cls: "ko",
      msg: "Stato unsafe: si ripristina lo stato precedente e " + T(t) + " attende, anche se le risorse richieste erano libere.",
    }));
  }
}

// ---------------------------------------------------------------- rendering

function render(root, sc, f) {
  const vname = sc.kind === "need" ? "Need" : "Request";
  const tbl = root.querySelector("tbody");
  const head = root.querySelector("thead");
  const cols = (label) => '<th colspan="3">' + label + "</th>";
  head.innerHTML =
    "<tr><th></th>" + cols("Allocation") + cols(vname) + "<th>finish</th></tr>" +
    "<tr><th></th>" + RES.map((r) => "<th>" + r + "</th>").join("").repeat(2) + "<th></th></tr>";
  tbl.innerHTML = f.alloc.map((a, i) => {
    const cls = f.chosen === i ? "chosen" : f.eligible.includes(i) ? "elig" : f.finish && f.finish[i] ? "done" : "";
    const ch = f.changed.row === i ? " changed" : "";
    const cells = a.map((x) => '<td class="' + ch + '">' + x + "</td>").join("") +
      f.vec[i].map((x, j) => '<td class="' + ch + (f.bad[i] && f.bad[i][j] ? " bad" : "") + '">' + x + "</td>").join("");
    const fin = f.finish ? (f.finish[i] ? "vero" : "falso") : "–";
    return '<tr class="' + cls + '"><td class="name">' + T(i) + "</td>" + cells + "<td>" + fin + "</td></tr>";
  }).join("");
  const av = root.querySelector(".avail span");
  av.innerHTML = "(" + f.avail.map((x, j) => (f.bad.avail && f.bad.avail[j] ? '<b style="display:inline;color:var(--accent);font-size:inherit">' + x + "</b>" : x)).join(",") + ")";
  av.className = f.changed.avail ? "changed" : "";
  const wk = root.querySelector(".work");
  wk.hidden = !f.showWork;
  if (f.showWork) {
    wk.querySelector("span").textContent = fmt(f.work);
    wk.querySelector("span").className = f.changed.work ? "changed" : "";
  }
  const rq = root.querySelector(".req");
  rq.hidden = !f.req;
  if (f.req) rq.querySelector("span").textContent = T(f.chosen) + " " + fmt(f.req);
  const sq = root.querySelector(".seqbox");
  sq.hidden = !f.showWork;
  if (f.showWork) sq.querySelector("span").textContent = f.seq && f.seq.length ? "⟨" + f.seq.map(T).join(", ") + "⟩" : "–";
  const msg = root.querySelector(".msg");
  msg.textContent = f.msg;
  msg.className = "msg " + f.cls;
}

function mount(root, scenarios) {
  root.innerHTML = `
    <div class="tabs" role="group"></div>
    <p class="desc"></p>
    <div class="grid">
      <div class="tablewrap"><table><thead></thead><tbody></tbody></table></div>
      <div class="side">
        <div class="vec avail"><b>Available</b><span></span></div>
        <div class="vec req"><b>Richiesta</b><span></span></div>
        <div class="vec work"><b>Work</b><span></span></div>
        <div class="vec seqbox"><b>Sequenza trovata</b><span class="seq"></span></div>
      </div>
    </div>
    <div class="msg" aria-live="polite"></div>
    <div class="controls">
      <button class="sec" data-a="reset">⟲ Ricomincia</button>
      <button class="sec" data-a="prev">← Indietro</button>
      <button data-a="next">Avanti →</button>
      <button class="sec" data-a="play">▶ Riproduci</button>
      <span class="count"></span>
    </div>
    <div class="legend">
      <span><i style="background:var(--elig)"></i>può terminare</span>
      <span><i style="background:var(--hl)"></i>thread scelto</span>
      <span><i style="background:var(--done)"></i>finish vero</span>
      <span><i style="background:var(--changed)"></i>valore appena cambiato</span>
    </div>`;
  const tabs = root.querySelector(".tabs");
  let sc, steps, k = 0, timer = null;
  const btn = (a) => root.querySelector('[data-a="' + a + '"]');
  function show() {
    render(root, sc, steps[k]);
    root.querySelector(".count").textContent = "passo " + (k + 1) + " / " + steps.length;
    btn("prev").disabled = k === 0;
    btn("next").disabled = k === steps.length - 1;
    if (k === steps.length - 1) stop();
  }
  function stop() { clearInterval(timer); timer = null; btn("play").textContent = "▶ Riproduci"; }
  function select(i) {
    stop();
    sc = scenarios[i];
    steps = sc.build();
    k = 0;
    tabs.querySelectorAll("button").forEach((b, j) => b.setAttribute("aria-pressed", String(j === i)));
    root.querySelector(".desc").textContent = sc.desc;
    show();
  }
  scenarios.forEach((s, i) => {
    const b = document.createElement("button");
    b.textContent = s.title;
    b.addEventListener("click", () => select(i));
    tabs.appendChild(b);
  });
  btn("next").addEventListener("click", () => { if (k < steps.length - 1) { k++; show(); } });
  btn("prev").addEventListener("click", () => { if (k > 0) { k--; show(); } });
  btn("reset").addEventListener("click", () => { stop(); k = 0; show(); });
  btn("play").addEventListener("click", () => {
    if (timer) return stop();
    if (k === steps.length - 1) k = 0;
    btn("play").textContent = "⏸ Pausa";
    show();
    timer = setInterval(() => { if (k < steps.length - 1) { k++; show(); } else stop(); }, 2200);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight") btn("next").click();
    if (e.key === "ArrowLeft") btn("prev").click();
  });
  select(0);
}
