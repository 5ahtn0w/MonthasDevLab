/* MonthasDevMind — dashboard locale, sola lettura (F041).
   Legge un'istantanea conforme a docs/dashboard-snapshot-contract.md (schema dashboard-snapshot/0).
   Regole: nessuna risorsa esterna, nessuno stile o script in linea, testo solo con textContent, solo GET. */
"use strict";
(function () {
  const TEXTS = window.MDM_TEXTS;
  const SCHEMA = "dashboard-snapshot/0";
  /* due soglie distinte: alla seconda lettura mancata la pagina lo dice, alla terza attenua il dato */
  const POLL_MS = 30000, POLL_MAX_MS = 240000, SLOW_MS = 4000, FAILS_ALERT = 2, FAILS_STALE = 3;
  const $ = (id) => document.getElementById(id);

  /* ---------- preferenze: solo scelte d'interfaccia nella memoria del browser, mai testo della repository ---------- */
  /* si salvano lingua, tema, raggruppamento e i due filtri a codice; la casella di ricerca no, perché contiene nomi di file */
  const PREF_KEY = "monthasdevmind.dashboard.prefs", GROUPS = ["file", "rule", "none"], THEMES = ["system", "light", "dark"];
  const code = (v) => (typeof v === "string" && /^[A-Za-z0-9_.-]{1,40}$/.test(v) ? v : "");
  function readPrefs() {
    try { const p = JSON.parse(localStorage.getItem(PREF_KEY) || "{}"); return p && typeof p === "object" ? p : {}; } catch (e) { return {}; }
  }
  const saved = readPrefs();
  const P = {
    lang: TEXTS[saved.lang] ? saved.lang : (TEXTS[(navigator.language || "").slice(0, 2).toLowerCase()] ? navigator.language.slice(0, 2).toLowerCase() : "en"),
    theme: THEMES.indexOf(saved.theme) >= 0 ? saved.theme : "system"
  };
  let T = TEXTS[P.lang];
  function savePrefs() {
    try { localStorage.setItem(PREF_KEY, JSON.stringify({ v: 1, lang: P.lang, theme: P.theme, group: F.group, priority: F.priority, category: F.category })); } catch (e) { /* memoria negata: la pagina funziona lo stesso */ }
  }
  function applyTheme() {
    if (P.theme === "system") document.documentElement.removeAttribute("data-theme"); else document.documentElement.setAttribute("data-theme", P.theme);
  }
  function options(sel, pairs, current) {
    clear(sel); pairs.forEach(([v, label]) => { const o = el("option", null, label); o.value = v; sel.appendChild(o); }); sel.value = current;
  }
  function applyStatic() {
    document.documentElement.lang = P.lang;
    document.querySelectorAll("[data-t]").forEach((n) => { n.textContent = T.ui[n.dataset.t]; });
    options($("f-group"), GROUPS.map((g) => [g, T.groups[g]]), F.group);
    options($("p-lang"), Object.keys(TEXTS).map((k) => [k, TEXTS[k].name]), P.lang);
    options($("p-theme"), THEMES.map((k) => [k, T.themes[k]]), P.theme);
  }

  /* ---------- piccoli costruttori di DOM: mai HTML, sempre testo ---------- */
  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); return n; }
  const num = (v) => (typeof v === "number" ? v.toLocaleString(T.locale) : "—");
  function when(iso) {
    const d = new Date(iso);
    if (!iso || isNaN(d)) return { short: "—", full: "" };
    const s = Math.round((Date.now() - d.getTime()) / 1000);
    const short = s < 0 ? d.toLocaleDateString(T.locale) : s < 90 ? T.rel.now : s < 5400 ? T.rel.min(Math.round(s / 60))
      : s < 129600 ? T.rel.h(Math.round(s / 3600)) : d.toLocaleDateString(T.locale);
    return { short, full: d.toLocaleString(T.locale) };
  }
  function copyButton(text) {
    const b = el("button", "btn small", T.copy);
    b.type = "button";
    b.addEventListener("click", () => {
      const done = () => { b.textContent = T.copied; setTimeout(() => { b.textContent = T.copy; }, 1600); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, () => {});
    });
    return b;
  }
  function command(text) {
    const w = el("span", "cmd");
    w.appendChild(el("code", null, text));
    w.appendChild(copyButton(text));
    return w;
  }

  /* ---------- i cinque stati di un riquadro ---------- */
  /* ok: solo il contenuto · partial: contenuto + riga · empty: frase · unavailable: motivo · error: motivo + riprova */
  function stateNote(sec, emptyText) {
    const st = sec && sec.state, diags = (sec && sec.diagnostics) || [];
    if (!sec) return note("unavailable", T.offNow, []);
    if (st === "empty") return note("empty", emptyText, []);
    if (st === "unavailable") {
      const notBuilt = diags.some((d) => /_missing$/.test(d) && d !== "index_missing" && d !== "analysis_history_missing");
      return note("unavailable", notBuilt ? T.notBuilt : (T.degraded[diags[0]] || T.offNow), diags);
    }
    if (st === "error") {
      const n = note("error", T.diag[diags[0]] || T.failed, diags);
      const b = el("button", "btn small", T.retry); b.type = "button"; b.addEventListener("click", () => load(true));
      n.appendChild(b);
      return n;
    }
    if (st === "partial") return note("partial", diags.map((d) => T.diag[d] || T.degraded[d] || (/^tool_unavailable:/.test(d) ? T.toolUnavailable(d.split(":")[1]) : "")).filter(Boolean).join(" ") || T.states.partial, diags);
    return null;
  }
  function note(kind, text, diags) {
    const n = el("p", "note " + kind);
    if (kind !== "empty") n.appendChild(el("strong", "tag", T.states[kind]));
    n.appendChild(el("span", null, " " + text + " "));
    diags.forEach((d) => n.appendChild(el("code", "diag", d)));
    return n;
  }
  const hasData = (sec) => sec && (sec.state === "ok" || sec.state === "partial") && sec.data;

  /* ---------- testa e avvisi ---------- */
  let SNAP = null, lastOk = 0, fails = 0, timer = null, lastJson = "", offMsg = "";
  function renderTop() {
    const r = SNAP.repository || {};
    $("repo-name").textContent = r.name || "";
    $("repo-name").hidden = r.name === document.querySelector(".brand").textContent;   // la repository del prodotto stesso: il nome non si ripete
    $("repo-head").textContent = r.head || "";
    $("repo-head").hidden = !r.head;
    $("foot-schema").textContent = SNAP.schema + " · " + location.host;
    document.title = (r.name ? r.name + " · " : "") + "MonthasDevMind";
  }
  function renderAge() {
    const a = $("age");
    if (!SNAP) { a.textContent = ""; return; }
    const g = new Date(SNAP.generated_at), s = Math.max(0, Math.round((Date.now() - (lastOk || g.getTime())) / 1000));
    a.textContent = s < 5 ? T.ageNow : T.age(s);
    a.title = isNaN(g) ? "" : g.toLocaleString(T.locale);
    const stale = fails >= FAILS_STALE;
    a.classList.toggle("old", stale); document.body.classList.toggle("stale", stale);
  }
  /* ordine degli avvisi: il servizio che non risponde, le proposte che aspettano una decisione, i degradi del dato */
  function renderAlerts() {
    const box = clear($("alerts"));
    if (offMsg) box.appendChild(alertRow("error", T[offMsg], null, null));
    const ap = SNAP && SNAP.sections.pending_approvals;
    if (hasData(ap) && ap.data.length) {
      const r = alertRow("info", T.approvals.alert(ap.data.length), null, null), b = el("button", "btn small", T.approvals.go);
      b.type = "button";
      b.addEventListener("click", () => { $("approvals").scrollIntoView({ block: "start" }); $("h-approvals").focus({ preventScroll: true }); });
      r.appendChild(b); box.appendChild(r);
    }
    ((SNAP && SNAP.degraded) || []).forEach((d) => box.appendChild(alertRow("warn", T.degraded[d.code] || d.detail || "", d.code, d.hint_command)));
  }
  function alertRow(kind, text, code, cmd) {
    const r = el("div", "alert " + kind);
    r.appendChild(el("span", "alert-text", text));
    if (code) r.appendChild(el("code", "diag", code));
    if (cmd) r.appendChild(command(cmd));
    return r;
  }

  /* ---------- affidabilità del dato: una riga, non un riquadro ---------- */
  function renderStatus() {
    const box = clear($("status")), sec = SNAP.sections.status, n = stateNote(sec, T.empty.status);
    if (n) box.appendChild(n);
    if (!sec || !sec.data || sec.data.indexed === false) return;
    const d = sec.data, dl = el("dl", "facts");
    const fact = (k, v, cls) => { const w = el("div", "fact"); w.appendChild(el("dt", null, k)); w.appendChild(el("dd", cls || null, v)); dl.appendChild(w); };
    fact(T.status.files, num(d.files), "n");
    fact(T.status.chunks, num(d.chunks), "n");
    fact(T.status.vectors, d.chunks ? `${num(d.vectors)} (${Math.round((100 * d.vectors) / d.chunks)}%)` : num(d.vectors), "n");
    fact(T.status.mode, T.modes[d.mode || ""] || d.mode);
    const unchecked = (sec.diagnostics || []).indexOf("freshness_unchecked") >= 0;
    const stale = (sec.diagnostics || []).indexOf("index_stale") >= 0, fr = d.freshness;
    /* «verificata» solo se il monitor ha guardato da poco: lo decide il servizio, qui si legge soltanto */
    fact(T.status.fresh, unchecked ? T.freshUnchecked : stale ? T.freshStale : T.freshOk + (fr ? " · " + when(fr.checked_at).short : ""), unchecked ? "muted" : stale ? "err-line" : null);
    box.appendChild(dl);
  }

  /* ---------- raccomandazioni ---------- */
  const F = { q: "", priority: code(saved.priority), category: code(saved.category), group: GROUPS.indexOf(saved.group) >= 0 ? saved.group : "file", open: "", proposal: "" };
  const fileOf = (t) => String(t || "").split("::")[0];
  const symOf = (t) => { const p = String(t || "").split("::"); return p.length > 1 ? p.slice(1).join("::") : ""; };
  /* i titoli ripetono il bersaglio («Ridurre la complessità di <bersaglio>»): nella riga resta l'azione, il bersaglio ha la sua colonna */
  function action(r) { const i = r.title.indexOf(r.target); return i > 3 ? r.title.slice(0, i).replace(/\s+(di|in|da|per)\s*$/i, "") : r.title; }
  function fillSelect(sel, values, current) {
    clear(sel); const o = el("option", null, T.all); o.value = ""; sel.appendChild(o);
    values.forEach((v) => { const x = el("option", null, v); x.value = v; sel.appendChild(x); });
    if (current && values.indexOf(current) < 0) { const x = el("option", null, current); x.value = current; sel.appendChild(x); }
    sel.value = current || "";
  }
  function renderRecs() {
    const box = clear($("recs-body")), sec = SNAP.sections.recommendations, n = stateNote(sec, T.empty.recommendations);
    $("tools").hidden = !hasData(sec) || !sec.data.length;
    $("recs-count").textContent = "";
    if (n) box.appendChild(n);
    if (sec && sec.state === "empty") n.appendChild(command("monthasdevmind recommendations record"));
    if (!hasData(sec)) return;
    const all = sec.data;
    if (T.engineLang && all.length) box.appendChild(el("p", "note empty", T.engineLang));
    fillSelect($("f-priority"), Array.from(new Set(all.map((r) => r.priority))).sort(), F.priority);
    fillSelect($("f-category"), Array.from(new Set(all.map((r) => r.category))).sort(), F.category);
    const q = F.q.trim().toLowerCase();
    const rows = all.filter((r) => (!F.priority || r.priority === F.priority) && (!F.category || r.category === F.category)
      && (!q || (r.title + " " + r.target + " " + r.rule_id).toLowerCase().indexOf(q) >= 0));
    const total = sec.page && typeof sec.page.total === "number" ? sec.page.total : all.length;
    $("recs-count").textContent = T.shown(rows.length, total);
    if ((q || F.priority || F.category) && total > all.length) box.appendChild(note("partial", T.searchLoaded(all.length, total), []));
    if (!rows.length) { box.appendChild(note("empty", T.empty.filtered, [])); return; }
    if (F.group === "none") box.appendChild(rowList(rows, true));
    else {
      const key = F.group === "rule" ? (r) => r.rule_id : (r) => fileOf(r.target), groups = new Map();
      rows.forEach((r) => { const k = key(r); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(r); });
      let i = 0;
      groups.forEach((list, k) => {
        const d = el("details", "group"); d.open = groups.size <= 6 || i < 3 || !!q; i++;
        const s = el("summary");
        s.appendChild(el("span", "g-name", k));
        s.appendChild(el("span", "g-count", T.group(list.length)));
        s.appendChild(el("span", "g-score n", Math.round(list[0].score)));
        d.appendChild(s); d.appendChild(rowList(list, F.group === "rule"));
        box.appendChild(d);
      });
    }
    if (sec.page && sec.page.next_cursor) box.appendChild(source() === "api/snapshot" ? moreButton(sec) : el("p", "note empty", T.more));
  }
  /* pagine successive dal servizio: si accodano all'istantanea in mano; un'istantanea nuova riparte dalle prime */
  function moreButton(sec) {
    const b = el("button", "btn", T.moreLoad(sec.page.total - sec.data.length)); b.type = "button";
    b.addEventListener("click", () => {
      b.disabled = true;
      fetch("api/recommendations?cursor=" + encodeURIComponent(sec.page.next_cursor), { method: "GET", cache: "no-store", credentials: "same-origin" })
        .then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
        .then((p) => {
          if (!Array.isArray(p.data) || !p.page) throw new Error("shape");
          const seen = new Set(sec.data.map((r) => r.stream_id));
          sec.data = sec.data.concat(p.data.filter((r) => !seen.has(r.stream_id))); sec.page = p.page; renderRecs();
        })
        .catch(() => { b.disabled = false; b.textContent = T.moreFail; });
    });
    return b;
  }
  function rowList(list, withFile) {
    const ol = el("ol", "rows");
    list.forEach((r) => {
      const li = el("li"), b = el("button", "row"); b.type = "button"; b.dataset.id = r.stream_id;
      if (r.stream_id === F.open) b.setAttribute("aria-current", "true");
      b.appendChild(el("span", "c-rank n", r.rank));
      const sc = el("span", "c-score"), m = el("meter"); m.min = 0; m.max = 100; m.value = r.score;
      m.setAttribute("aria-hidden", "true");
      sc.appendChild(el("span", "n", Math.round(r.score))); sc.appendChild(m); b.appendChild(sc);
      b.appendChild(el("span", "c-pri", r.priority));
      const main = el("span", "c-main");
      main.appendChild(el("span", "c-act", action(r)));
      main.appendChild(el("code", "c-target", withFile ? r.target : (symOf(r.target) || r.target)));
      b.appendChild(main);
      const fl = el("span", "c-flags");
      if (r.hypothesis) fl.appendChild(el("span", "flag", T.flags.hypothesis));
      if (r.regression) fl.appendChild(el("span", "flag strong", T.flags.regression));
      b.appendChild(fl);
      const w = when(r.updated_at), tm = el("span", "c-when", w.short); tm.title = w.full; b.appendChild(tm);
      b.title = r.title;
      b.setAttribute("aria-label", `${r.rank}. ${r.title}. ${T.detail.total} ${Math.round(r.score)}, ${r.priority}`);
      li.appendChild(b); ol.appendChild(li);
    });
    return ol;
  }

  /* ---------- dettaglio: pannello laterale, non una finestra che blocca ---------- */
  /* la raccomandazione intera (soluzione, passi di verifica, prove) si legge a parte, una voce per volta */
  const DOCS = new Map();   // identificativo → { state: loading | ok | gone | fail, doc }
  function loadRec(id, quiet) {
    const had = DOCS.get(id), snap = SNAP;
    DOCS.set(id, quiet && had ? Object.assign({}, had, { busy: true }) : { state: "loading" });
    fetch("api/recommendation?id=" + encodeURIComponent(id), { method: "GET", cache: "no-store", credentials: "same-origin" })
      .then((r) => { if (r.status === 404) return null; if (!r.ok) throw new Error(String(r.status)); return r.json(); })
      .then((doc) => { if (doc && (doc.stream_id !== id || !doc.recommendation)) throw new Error("shape"); DOCS.set(id, doc ? { state: "ok", doc } : { state: "gone" }); })
      .catch(() => { DOCS.set(id, quiet && had ? Object.assign({}, had, { busy: false, failedOn: snap }) : { state: "fail" }); })
      .then(() => { if (F.open === id) renderDetail(); });
  }
  function recFull(body, got, id) {
    const D = T.detail, d = got && got.state === "ok" ? got.doc.recommendation : null;
    if (!d) {
      const text = !got ? D.needsService : got.state === "loading" ? D.loading : got.state === "gone" ? D.gone : D.fail;
      const p = el("p", "note " + (got && got.state === "fail" ? "error" : "empty"), text);
      if (got && got.state === "fail") { const b = el("button", "btn small", T.retry); b.type = "button"; b.addEventListener("click", () => loadRec(id, false)); p.appendChild(document.createTextNode(" ")); p.appendChild(b); }
      body.appendChild(p);
      return;
    }
    if (d.description) { body.appendChild(el("h3", null, D.describe)); body.appendChild(el("p", "prose", d.description)); }
    if (d.proposed_solution) { body.appendChild(el("h3", null, D.solution)); body.appendChild(el("p", "prose", d.proposed_solution)); }
    if (d.verification_steps && d.verification_steps.length) {
      body.appendChild(el("h3", null, D.verify));
      const ol = el("ol", "steps"); d.verification_steps.forEach((s) => ol.appendChild(el("li", null, s))); body.appendChild(ol);
    }
    const dl = el("dl", "kv");
    const kv = (k, v) => { dl.appendChild(el("dt", null, k)); dl.appendChild(el("dd", v === null || v === undefined ? "muted" : null, v === null || v === undefined ? D.missing : v)); };
    kv(D.confidence, d.confidence); kv(D.effort, d.effort); kv(D.impact, typeof d.impact === "number" ? num(d.impact) : null); kv(D.risk, d.change_risk);
    body.appendChild(dl);
    body.appendChild(el("h3", null, D.evidence));
    if (d.evidence && d.evidence.length) {
      const ul = el("ul", "ev");
      d.evidence.forEach((e) => {
        const li = el("li");
        li.appendChild(el("code", null, e.file ? e.file + (e.line ? ":" + e.line : "") : e.ref));
        li.appendChild(el("span", "muted", " " + [e.file ? e.ref : "", e.kind, e.source].filter(Boolean).join(" · ")));
        if (e.detail) li.appendChild(el("div", null, e.detail));
        ul.appendChild(li);
      });
      body.appendChild(ul);
    } else body.appendChild(el("p", "note empty", D.noEvidence));
    if (d.affected_files && d.affected_files.length > 1) {
      body.appendChild(el("h3", null, D.files));
      const ul = el("ul", "ev"); d.affected_files.forEach((f) => { const li = el("li"); li.appendChild(el("code", null, f)); ul.appendChild(li); }); body.appendChild(ul);
    }
  }
  function renderDetail() {
    const sec = SNAP && SNAP.sections.recommendations, row = hasData(sec) ? sec.data.find((x) => x.stream_id === F.open) : null;
    const live = source() === "api/snapshot";
    let got = F.open ? DOCS.get(F.open) : null;
    /* si legge alla prima apertura e si rilegge quando l'istantanea dice che la voce è cambiata */
    if (live && SNAP && F.open && (!got || (got.state === "ok" && !got.busy && row && got.doc.updated_at !== row.updated_at && got.failedOn !== SNAP))) {
      loadRec(F.open, !!got); got = DOCS.get(F.open);
    }
    /* una voce oltre le pagine caricate (collegamento copiato) si apre lo stesso: i suoi dati arrivano dal servizio */
    const r = row || (got && got.state === "ok" ? got.doc : null) || (live && got ? { pending: true } : null);
    const ap = SNAP && SNAP.sections.pending_approvals, pr = !r && hasData(ap) ? ap.data.find((x) => x.proposal_id === F.proposal) : null;
    const box = $("detail");
    document.body.classList.toggle("with-detail", !!(r || pr));
    box.classList.toggle("wide", !!pr);
    box.hidden = !(r || pr);
    if (pr) { renderProposal(pr); return; }
    if (!r) return;
    if (r.pending) { $("d-title").textContent = T.detail.title(F.open); recFull(clear($("d-body")), got, F.open); return; }
    $("d-title").textContent = r.title;
    const body = clear($("d-body")), dl = el("dl", "kv");
    const kv = (k, v, mono) => { dl.appendChild(el("dt", null, k)); const dd = el("dd"); dd.appendChild(mono ? el("code", null, v) : document.createTextNode(String(v))); dl.appendChild(dd); return dd; };
    kv(T.detail.state, r.status + (r.hypothesis ? " · " + T.flags.hypothesis : "") + (r.regression ? " · " + T.flags.regression : ""));
    kv(T.detail.category, r.category); kv(T.detail.severity, r.severity); kv(T.detail.rule, r.rule_id, true);
    kv(T.detail.target, r.target, true).appendChild(copyButton(r.target));
    kv(T.detail.updated, when(r.updated_at).full); kv(T.detail.id, r.stream_id, true);
    body.appendChild(dl);
    recFull(body, live ? got : null, r.stream_id);
    body.appendChild(el("h3", null, T.detail.why)); body.appendChild(el("p", null, r.rank_reason || "—"));
    const bd = r.breakdown || {};
    if (bd.factors && bd.factors.length) {
      body.appendChild(el("h3", null, T.detail.score));
      const t = el("table", "tbl"), hr = el("tr");
      [T.detail.factor, T.detail.raw, T.detail.weight, T.detail.points].forEach((h, i) => { const th = el("th", i > 1 ? "n" : null, h); th.scope = "col"; hr.appendChild(th); });
      const th = el("thead"); th.appendChild(hr); t.appendChild(th);
      const tb = el("tbody");
      bd.factors.forEach((f) => {
        const tr = el("tr"); const h = el("th", null, f.name); h.scope = "row"; tr.appendChild(h);
        tr.appendChild(el("td", f.missing ? "muted" : null, f.missing ? T.detail.missing : f.raw));
        tr.appendChild(el("td", "n", num(Math.round(f.weight * 100)) + "%"));
        tr.appendChild(el("td", "n", f.contribution.toLocaleString(T.locale, { maximumFractionDigits: 1 })));
        tb.appendChild(tr);
      });
      const foot = (k, v) => { const tr = el("tr", "sum"); const h = el("th", null, k); h.scope = "row"; h.colSpan = 3; tr.appendChild(h); tr.appendChild(el("td", "n", v)); tb.appendChild(tr); };
      if (bd.penalty) foot(T.detail.penalty, "−" + bd.penalty);
      foot(T.detail.total, r.score.toLocaleString(T.locale, { maximumFractionDigits: 1 }));
      t.appendChild(tb); body.appendChild(t);
      body.appendChild(el("p", "muted small-text", [bd.policy_version, bd.profile].filter(Boolean).join(" · ")));
    }
  }
  /* una voce aperta per volta: una raccomandazione (kind "open") oppure una proposta (kind "proposal") */
  const opener = (kind, id) => id && document.querySelector(kind === "open" ? `.row[data-id="${CSS.escape(id)}"]` : `.prop[data-proposal="${CSS.escape(id)}"]`);
  function openDetail(kind, id, focus) {
    F.open = kind === "open" ? id : ""; F.proposal = kind === "proposal" ? id : ""; writeHash(); renderDetail();
    document.querySelectorAll(".row[aria-current], .prop[aria-current]").forEach((b) => b.removeAttribute("aria-current"));
    const b = opener(kind, id);
    if (b) b.setAttribute("aria-current", "true");
    if (id && focus) $("d-title").focus();
  }
  function closeDetail() {
    const kind = F.proposal ? "proposal" : "open", id = F.proposal || F.open; openDetail("", "", false);
    const b = opener(kind, id); if (b) b.focus();
  }

  /* ---------- proposta in attesa: i fatti dell'istantanea più il diff intero, letto a parte ---------- */
  const PROPS = new Map();   // identificativo → { state: loading | ok | gone | fail, doc }. L'identificativo è l'impronta del diff: non cambia mai
  function loadProposal(id) {
    PROPS.set(id, { state: "loading" });
    fetch("api/proposal?id=" + encodeURIComponent(id), { method: "GET", cache: "no-store", credentials: "same-origin" })
      .then((r) => { if (r.status === 404) return null; if (!r.ok) throw new Error(String(r.status)); return r.json(); })
      .then((doc) => { PROPS.set(id, doc ? { state: "ok", doc } : { state: "gone" }); })
      .catch(() => { PROPS.set(id, { state: "fail" }); })
      .then(() => { if (F.proposal === id) renderDetail(); });
  }
  function diffBlock(text) {
    const lines = text.replace(/\n$/, "").split("\n"), wrap = el("div"), pre = el("pre", "diff");
    let inHunk = false;
    lines.forEach((line) => {
      let k = "";
      if (line.indexOf("diff --git ") === 0) { inHunk = false; k = "f"; }
      else if (line.indexOf("@@") === 0) { inHunk = true; k = "h"; }
      else if (!inHunk) k = "f";
      else if (line[0] === "+") k = "a";
      else if (line[0] === "-") k = "d";
      pre.appendChild(el("span", k ? "dl " + k : "dl", line + "\n"));
    });
    pre.tabIndex = 0; pre.setAttribute("role", "region"); pre.setAttribute("aria-label", T.approvals.diffLabel);
    wrap.appendChild(el("p", "muted small-text", T.approvals.diffLines(num(lines.length))));
    wrap.appendChild(pre);
    return wrap;
  }
  function outcome(x) {
    const blocked = x.blockers.length > 0, A = T.approvals;
    return { cls: blocked ? "err-line" : null, text: blocked ? A.blocked + " " + x.blockers.join(", ") : (x.tests_passed ? A.green : A.unverified) };
  }
  function renderProposal(x) {
    const A = T.approvals, body = clear($("d-body")), dl = el("dl", "kv");
    $("d-title").textContent = A.title(x.proposal_id);
    const kv = (k, v, cls) => { dl.appendChild(el("dt", null, k)); return dl.appendChild(el("dd", cls || null, v)); };
    const o = outcome(x), live = source() === "api/snapshot";
    if (live && !PROPS.has(x.proposal_id)) loadProposal(x.proposal_id);
    const got = PROPS.get(x.proposal_id) || { state: "example" }, doc = got.doc;
    kv(A.target, x.target); kv(A.action, "").appendChild(el("code", null, x.action));
    kv(A.requested, when(x.requested_at).full); kv(A.expires, when(x.expires_at).full);
    kv(A.outcome, o.text, o.cls);
    if (x.unknown.length) kv(A.unknown, x.unknown.join(" · "));
    if (x.risks.length) kv(A.risks, x.risks.join(" · "));
    if (doc && doc.base_sha) kv(A.base, "").appendChild(el("code", null, doc.base_sha.slice(0, 12)));
    if (doc && doc.origin) kv(A.origin, "").appendChild(el("code", null, doc.origin));
    body.appendChild(dl);
    body.appendChild(el("h3", null, A.decide));
    const cmd = el("p", "decide"); cmd.appendChild(command(x.decide_command)); body.appendChild(cmd);
    body.appendChild(el("p", "muted small-text", A.decideNote));
    if (doc && (doc.intent || doc.rationale)) {
      body.appendChild(el("h3", null, A.why));
      if (doc.intent) body.appendChild(el("p", null, doc.intent));
      if (doc.rationale) body.appendChild(el("p", "muted", doc.rationale));
    }
    body.appendChild(el("h3", null, `${A.files} (${num(x.changed_files.length)})`));
    const ul = el("ul", "files"); x.changed_files.forEach((f) => { ul.appendChild(el("li")).appendChild(el("code", null, f)); }); body.appendChild(ul);
    body.appendChild(el("h3", null, A.diff));
    if (got.state === "ok" && typeof doc.diff === "string") body.appendChild(diffBlock(doc.diff));
    else if (got.state === "fail") {
      const n = note("error", A.diffFail, []), b = el("button", "btn small", T.retry); b.type = "button";
      b.addEventListener("click", () => { loadProposal(x.proposal_id); renderDetail(); }); n.appendChild(b); body.appendChild(n);
    } else body.appendChild(el("p", "note empty", { ok: A.diffNone, loading: A.diffLoading, gone: A.diffGone, example: A.diffNeedsService }[got.state]));
  }

  /* ---------- andamento, qualità, sezioni in arrivo, registro ---------- */
  function renderTrend() {
    const box = clear($("trend")), sec = SNAP.sections.trend, n = stateNote(sec, T.empty.trend);
    if (n) box.appendChild(n);
    if (!hasData(sec)) return;
    const d = sec.data, dl = el("dl", "facts");
    const fact = (k, v) => { const w = el("div", "fact"); w.appendChild(el("dt", null, k)); w.appendChild(el("dd", "n", v)); dl.appendChild(w); };
    fact(T.trend.total, num(d.total)); fact(T.trend.regressions, num(d.regressions));
    Object.keys(d.by_status || {}).sort().forEach((k) => fact(T.recStatus[k] || k, num(d.by_status[k])));
    box.appendChild(dl);
    /* il contratto dà una lista di {day,count}; il motore oggi un oggetto data→conteggio: si leggono entrambe */
    const raw = d.created_per_day || [];
    const days = Array.isArray(raw) ? raw : Object.keys(raw).sort().map((k) => ({ day: k, count: raw[k] }));
    if (days.length > 2) {   // con uno o due giorni una linea non dice niente: resta la tabella
      const max = Math.max.apply(null, days.map((x) => x.count)) || 1, W = 240, H = 44;
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("class", "spark"); svg.setAttribute("role", "img");
      svg.setAttribute("aria-label", T.trend.perDay);
      const p = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
      p.setAttribute("points", days.map((x, i) => `${(i * W) / (days.length - 1)},${H - 2 - ((H - 6) * x.count) / max}`).join(" "));
      svg.appendChild(p); box.appendChild(svg);
    }
    if (days.length) {
      const t = el("table", "tbl"), cap = el("caption", null, T.trend.perDay); t.appendChild(cap);
      const tb = el("tbody");
      days.slice(-7).forEach((x) => { const tr = el("tr"); const h = el("th", null, x.day); h.scope = "row"; tr.appendChild(h); tr.appendChild(el("td", "n", num(x.count))); tb.appendChild(tr); });
      t.appendChild(tb); box.appendChild(t);
    }
  }
  function renderQuality() {
    const box = clear($("quality")), sec = SNAP.sections.quality, n = stateNote(sec, T.empty.quality);
    if (n) box.appendChild(n);
    if (!hasData(sec)) return;
    const d = sec.data;
    box.appendChild(el("p", d.complete ? "ok-line" : "warn-line", d.complete ? T.quality.complete : T.quality.incomplete));
    const t = el("table", "tbl"), hr = el("tr");
    [T.quality.tool, T.quality.result, T.quality.findings].forEach((h, i) => { const th = el("th", i === 2 ? "n" : null, h); th.scope = "col"; hr.appendChild(th); });
    const th = el("thead"); th.appendChild(hr); t.appendChild(th);
    const tb = el("tbody");
    (d.tools || []).forEach((x) => {
      const tr = el("tr"); const h = el("th", null, x.name); h.scope = "row"; tr.appendChild(h);
      const td = el("td", x.status === "ok" ? null : "warn-line", x.status); if (x.reason) { td.appendChild(document.createTextNode(" ")); td.appendChild(el("code", "diag", x.reason)); }
      tr.appendChild(td); tr.appendChild(el("td", "n", num(x.findings)));
      tb.appendChild(tr);
    });
    t.appendChild(tb); box.appendChild(t);
  }
  function renderAnalyses() {
    const box = clear($("recent_analyses")), sec = SNAP.sections.recent_analyses, n = stateNote(sec, T.empty.analyses);
    if (n) box.appendChild(n);
    box.closest(".panel").classList.toggle("quiet", !hasData(sec) || !sec.data.length);
    if (!hasData(sec) || !sec.data.length) return;
    const A = T.analyses, wrap = el("div", "scroll"), t = el("table", "tbl"), hr = el("tr");
    [A.when, A.kind, A.outcome, A.detail, T.log.correlation].forEach((h) => { const th = el("th", null, h); th.scope = "col"; hr.appendChild(th); });
    const th = el("thead"); th.appendChild(hr); t.appendChild(th);
    const tb = el("tbody");
    sec.data.forEach((x) => {
      const tr = el("tr"), w = when(x.finished_at), at = el("td", null, w.short), good = x.status === "ok";
      at.title = w.full; tr.appendChild(at);
      const took = x.duration_ms < 1000 ? x.duration_ms + " ms" : (x.duration_ms / 1000).toLocaleString(T.locale, { maximumFractionDigits: 1 }) + " s";
      /* nella colonna stretta: i conteggi a zero e il totale dei chunk non dicono nulla, il resto sì */
      const keys = Object.keys(x.counts).sort().filter((k) => k !== "chunks" && x.counts[k] !== 0);
      const kind = el("td", null, A.kinds[x.kind] || x.kind);
      kind.appendChild(el("div", "muted", A.triggers[x.trigger] || x.trigger));
      tr.appendChild(kind);
      const out = el("td", good ? null : "err-line", (A.status[x.status] || x.status) + (x.reason ? " (" + x.reason + ")" : ""));
      out.appendChild(el("div", "muted", took));
      tr.appendChild(out);
      tr.appendChild(el("td", null, keys.length ? keys.map((k) => (A.counts[k] || k.replace(/^severity_/, "")) + " " + num(x.counts[k])).join(" · ") : A.nothing));
      /* lo stesso identificativo che compare nel registro qui sotto: lega l'analisi alle sue righe */
      const op = el("td"); op.appendChild(el("code", null, x.correlation_id || "—")); tr.appendChild(op);
      tb.appendChild(tr);
    });
    t.appendChild(tb); wrap.appendChild(t); box.appendChild(wrap);
  }
  function renderApprovals() {
    const box = clear($("pending_approvals")), sec = SNAP.sections.pending_approvals, n = stateNote(sec, T.empty.approvals);
    if (n) box.appendChild(n);
    box.closest(".panel").classList.toggle("quiet", !hasData(sec) || !sec.data.length);
    if (!hasData(sec) || !sec.data.length) return;
    const A = T.approvals, ol = el("ol", "rows");
    sec.data.forEach((x) => {
      const li = el("li"), b = el("button", "prop"), o = outcome(x), head = el("span", "p-head"), meta = el("span", "p-meta");
      b.type = "button"; b.dataset.proposal = x.proposal_id;
      if (x.proposal_id === F.proposal) b.setAttribute("aria-current", "true");
      head.appendChild(el("code", null, x.proposal_id)); head.appendChild(el("span", "p-target", x.target));
      meta.appendChild(el("span", null, A.filesN(x.changed_files.length)));
      meta.appendChild(el("span", o.cls, o.text));
      meta.appendChild(el("span", null, `${A.expires.toLowerCase()} ${when(x.expires_at).full}`));
      b.appendChild(head); b.appendChild(meta); li.appendChild(b); ol.appendChild(li);
    });
    box.appendChild(ol);
  }
  function renderLog() {
    const box = clear($("errors")), sec = SNAP.sections.errors, n = stateNote(sec, T.empty.errors);
    if (n) box.appendChild(n);
    if (!hasData(sec) || !sec.data.length) return;
    const wrap = el("div", "scroll"), t = el("table", "tbl wide"), hr = el("tr");
    [T.log.at, T.log.operation, T.log.code, T.log.correlation].forEach((h) => { const th = el("th", null, h); th.scope = "col"; hr.appendChild(th); });
    const th = el("thead"); th.appendChild(hr); t.appendChild(th);
    const tb = el("tbody");
    sec.data.forEach((x) => {
      const tr = el("tr"), w = when(x.at), td = el("td", null, w.full || "—");
      tr.appendChild(td); tr.appendChild(el("td", null, x.operation));
      const c = el("td", /^(error|critical)$/i.test(x.level) ? "err-line" : null, x.code); tr.appendChild(c);
      const k = el("td"); k.appendChild(el("code", null, x.correlation_id || "—")); tr.appendChild(k);
      tb.appendChild(tr);
    });
    t.appendChild(tb); wrap.appendChild(t); box.appendChild(wrap);
  }

  /* ---------- dati: un'istantanea per volta, solo GET ---------- */
  function source() {
    const p = new URLSearchParams(location.search).get("snapshot");   // solo i tre esempi distribuiti, mai un indirizzo libero
    return p && /^examples\/[a-z]+\.json$/.test(p) ? p : "api/snapshot";
  }
  function renderAll() {
    renderTop(); renderAlerts(); renderStatus(); renderRecs(); renderDetail(); renderTrend(); renderQuality();
    renderAnalyses(); renderApprovals(); renderLog(); renderAge();
    $("page").hidden = false;
  }
  function load(manual) {
    clearTimeout(timer);
    const btn = $("refresh"); btn.disabled = true;
    const slow = setTimeout(() => { if (!SNAP) $("age").textContent = T.slow; }, SLOW_MS);
    if (!SNAP) $("age").textContent = T.loading;
    fetch(source(), { method: "GET", cache: "no-store", credentials: "same-origin" })
      .then((r) => { if (!r.ok) throw new Error("http"); return r.text(); })
      .then((txt) => {
        const j = JSON.parse(txt);
        if (j.schema !== SCHEMA) { offMsg = "schema"; fails = FAILS_STALE; renderAlerts(); renderAge(); return; }
        const was = offMsg; fails = 0; lastOk = Date.now(); offMsg = "";
        if (txt !== lastJson) { lastJson = txt; SNAP = j; renderAll(); }   // niente cambia: la lista resta ferma sotto il cursore
        else { if (was) renderAlerts(); renderAge(); }
      })
      .catch(() => {
        fails++;
        if (fails >= FAILS_ALERT || !SNAP || manual) { offMsg = SNAP ? "offline" : "offNow"; renderAlerts(); if (SNAP) renderAge(); else $("age").textContent = ""; }
      })
      .then(() => {
        clearTimeout(slow); btn.disabled = false;
        if (!document.hidden) timer = setTimeout(load, Math.min(POLL_MAX_MS, POLL_MS * Math.pow(2, Math.min(fails, 3))));
      });
  }

  /* ---------- indirizzo: filtri e voce aperta sopravvivono al ricaricamento ---------- */
  function writeHash() {
    const p = new URLSearchParams();
    ["q", "priority", "category", "open", "proposal"].forEach((k) => { if (F[k]) p.set(k, F[k]); });
    if (F.group !== "file") p.set("group", F.group);
    const h = p.toString();
    history.replaceState(null, "", location.pathname + location.search + (h ? "#" + h : ""));
  }
  function readHash() {
    const p = new URLSearchParams(location.hash.slice(1));
    /* l'indirizzo vince sulle preferenze salvate: un collegamento copiato riapre la stessa vista */
    F.q = p.get("q") || ""; F.open = p.get("open") || ""; F.proposal = F.open ? "" : code(p.get("proposal"));
    if (p.has("priority")) F.priority = code(p.get("priority"));
    if (p.has("category")) F.category = code(p.get("category"));
    if (GROUPS.indexOf(p.get("group")) >= 0) F.group = p.get("group");
    $("q").value = F.q;
  }

  /* ---------- eventi ---------- */
  $("tools").addEventListener("submit", (e) => e.preventDefault());
  $("q").addEventListener("input", () => { F.q = $("q").value; writeHash(); if (SNAP) renderRecs(); });
  [["f-priority", "priority"], ["f-category", "category"], ["f-group", "group"]].forEach(([id, k]) =>
    $(id).addEventListener("change", () => { F[k] = $(id).value; writeHash(); savePrefs(); if (SNAP) renderRecs(); }));
  $("recs-body").addEventListener("click", (e) => { const b = e.target.closest(".row"); if (b) openDetail("open", b.dataset.id, true); });
  $("pending_approvals").addEventListener("click", (e) => { const b = e.target.closest(".prop"); if (b) openDetail("proposal", b.dataset.proposal, true); });
  $("prefs").addEventListener("submit", (e) => e.preventDefault());
  $("p-lang").addEventListener("change", () => {
    P.lang = TEXTS[$("p-lang").value] ? $("p-lang").value : P.lang; T = TEXTS[P.lang]; savePrefs(); applyStatic();
    if (SNAP) renderAll(); else renderAlerts();
  });
  $("p-theme").addEventListener("change", () => { P.theme = THEMES.indexOf($("p-theme").value) >= 0 ? $("p-theme").value : "system"; savePrefs(); applyTheme(); });
  $("d-close").addEventListener("click", closeDetail);
  $("refresh").addEventListener("click", () => load(true));
  document.addEventListener("visibilitychange", () => { if (document.hidden) clearTimeout(timer); else load(false); });
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName);
    if (e.key === "Escape") { if (!$("detail").hidden) { closeDetail(); e.preventDefault(); } else if (typing) e.target.blur(); return; }
    if (typing) return;
    if (e.key === "/") { $("q").focus(); e.preventDefault(); return; }
    if (e.key === "j" || e.key === "k" || e.key === "ArrowDown" || e.key === "ArrowUp") {
      const rows = Array.from(document.querySelectorAll(".row")).filter((b) => b.offsetParent !== null);
      if (!rows.length) return;
      const i = rows.indexOf(document.activeElement), next = e.key === "j" || e.key === "ArrowDown" ? Math.min(rows.length - 1, i + 1) : Math.max(0, i - 1);
      if (i < 0 && e.key.indexOf("Arrow") === 0) return;   // le frecce scorrono la pagina finché non si è dentro l'elenco
      rows[i < 0 ? 0 : next].focus(); e.preventDefault();
    }
  });
  setInterval(renderAge, 5000);
  applyTheme(); readHash(); applyStatic(); load(false);
})();
