(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const doc = document.documentElement, root = doc.dataset.root, tail = doc.dataset.tail;
  const store = {
    get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, typeof v === "string" ? v : JSON.stringify(v)); } catch { /* private window */ } },
    raw(k) { try { return localStorage.getItem(k); } catch { return null; } },
  };
  const noteUrl = (slug, frag = "") => `${root}notes/${slug}/${tail}${frag ? "#" + frag : ""}`;
  const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  const fold = s => s.toLowerCase().replace(/[’‘]/g, "'").replace(/[“”]/g, '"').replace(/[–—]/g, "-");
  const flash = (b, t) => { const was = b.textContent; b.textContent = t; setTimeout(() => (b.textContent = was), 1600); };
  const copy = async (text, b) => {
    try { await navigator.clipboard.writeText(text); flash(b, "Copied"); } catch { flash(b, "Copy blocked"); }
  };

  /* theme */
  $("[data-theme-toggle]").onclick = () => {
    const dark = doc.dataset.theme ? doc.dataset.theme === "dark" : matchMedia("(prefers-color-scheme:dark)").matches;
    doc.dataset.theme = dark ? "light" : "dark";
    store.set("sl-theme", doc.dataset.theme);
  };

  /* ------------------------------------------------------------ search */
  const dlg = $("#search"), q = $("#q"), hits = $("#hits"), facets = $("#facets");
  let data, loading, facet = "";
  const load = () => loading ??= fetch(`${root}assets/search.json`).then(r => { if (!r.ok) throw r; return r.json(); }).then(d => {
    for (const n of d.notes) { n.ft = fold(n.t); n.fx = n.x.map(s => fold(s[2])); }
    data = d;
  }).catch(e => { loading = null; throw e; });

  const passage = s => {
    const m = fold(s).trim().match(/^((?:[1-3]\s?)?[a-z][a-z ]*?)\.?\s*(?:(\d+)(?::(\d+))?.*)?$/);
    if (!m) return null;
    const key = m[1].replace(/^([1-3])\s?/, "$1 ").trim(), book = data.books[key];
    return book ? { book, ch: +m[2] || 0, v: +m[3] || 0 } : null;
  };
  const terms = s => {
    const out = [];
    fold(s).replace(/"([^"]+)"|(\S+)/g, (_, p, w) => { const t = (p ?? w).replace(/^[^\w']+|[^\w']+$/g, ""); if (t) out.push(t); });
    return out;
  };
  const rx = ts => new RegExp(`(${ts.map(t => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/'/g, "['’‘]").replace(/-/g, "[-–—]")).sort((a, b) => b.length - a.length).join("|")})`, "gi");
  const snippet = (text, at, re) => {
    let a = Math.max(0, at - 70), b = Math.min(text.length, at + 150);
    if (a) a = text.indexOf(" ", a) + 1;
    if (b < text.length) b = text.lastIndexOf(" ", b);
    return (a ? "… " : "") + text.slice(a, b).split(re).map((p, i) => i % 2 ? `<mark>${esc(p)}</mark>` : esc(p)).join("") + (b < text.length ? " …" : "");
  };
  const card = (n, body) => `<div class="hit"><a href="${noteUrl(n.u)}">${esc(n.t)}</a><span class="meta">${n.s ? `<span>${esc(n.s)}</span>` : ""}<span>${esc(n.d)}</span></span>${body}</div>`;

  function run() {
    const text = q.value.trim();
    store.set("sl-q", JSON.stringify(text));
    if (!data) return;
    if (text.length < 2) {
      facets.hidden = true;
      hits.innerHTML = `<p>Search the full text of ${data.notes.length} messages. Put a phrase in “quotes”, or type a passage. Try one:</p><p>${["Romans 8", "Eph 5:22", "“new creation”", "root of bitterness"].map(t => `<button data-try="${esc(t)}">${t}</button>`).join("")}</p>`;
      return;
    }
    const ref = passage(text);
    let found;
    if (ref) {
      found = data.notes.map(n => {
        const ps = n.p.filter(p => p[0] === ref.book && (!ref.ch || (p[1] && ref.ch >= p[1] && ref.ch <= p[2])));
        const exact = ps.some(p => p[3] && p[3] === ref.v);
        return ps.length && { n, score: exact ? 2 : 1, body: `<span class="ref">${ps.map(p => esc(p[4])).filter((x, i, a) => a.indexOf(x) === i).slice(0, 5).join("; ")}</span>` };
      }).filter(Boolean);
    }
    if (!found?.length) {
      const ts = terms(text);
      if (!ts.length) { hits.innerHTML = ""; return; }
      const re = rx(ts), whole = fold(text).replace(/"/g, "");
      found = data.notes.map(n => {
        const all = [n.ft, fold(n.s), fold(n.r), ...n.fx];
        if (!ts.every(t => all.some(x => x.includes(t)))) return null;
        let score = ts.reduce((s, t) => s + (n.ft.includes(t) ? 30 : 0) + (fold(n.r).includes(t) ? 8 : 0) + (fold(n.s).includes(t) ? 25 : 0), 0) + (n.ft.includes(whole) ? 60 : 0);
        const secs = n.fx.map((x, i) => {
          const has = ts.filter(t => x.includes(t)), phrase = x.indexOf(whole);
          let c = 0; for (const t of has) c += Math.min(6, x.split(t).length - 1);
          const w = (phrase >= 0 && ts.length > 1 ? 40 : 0) + has.length * 6 + c;
          return { i, w: has.length ? w * (i ? 1 : 1.5) : 0, at: phrase >= 0 ? phrase : has.length ? x.indexOf(has[0]) : -1 };
        }).filter(s => s.w).sort((a, b) => b.w - a.w);
        score += secs.slice(0, 3).reduce((s, x) => s + x.w, 0);
        return { n, score, body: secs.slice(0, 2).map(s => `<a class="snip" data-h="${esc(ts.join("|"))}" href="${noteUrl(n.u, n.x[s.i][1])}"><b>${esc(n.x[s.i][0])}</b><br>${snippet(n.x[s.i][2], s.at, re)}</a>`).join("") };
      }).filter(Boolean);
    }
    const by = {};
    for (const f of found) for (const s of f.n.s.split(" and ")) if (s) by[s] = (by[s] || 0) + 1;
    const names = Object.entries(by).sort((a, b) => b[1] - a[1]);
    if (facet && !by[facet]) facet = "";
    facets.hidden = names.length < 2;
    facets.innerHTML = [["", found.length], ...names].map(([s, c]) => `<button data-facet="${esc(s)}" aria-pressed="${s === facet}">${esc(s || "Everyone")} ${c}</button>`).join("");
    const shown = found.filter(f => !facet || f.n.s.split(" and ").includes(facet)).sort((a, b) => b.score - a.score);
    hits.innerHTML = shown.length
      ? `<p>${shown.length} message${shown.length > 1 ? "s" : ""}</p>` + shown.slice(0, 60).map(f => card(f.n, f.body)).join("") + (shown.length > 60 ? "<p>Showing the closest 60. Add a word to narrow it.</p>" : "")
      : `<p>No message contains all of those words. Try fewer words, or a different spelling.</p>`;
    hits.scrollTop = 0;
  }
  const openSearch = async () => {
    if (!dlg.open) dlg.showModal();
    q.value = q.value || store.get("sl-q", "") || "";
    q.select();
    if (!data) hits.innerHTML = "<p>Opening the library…</p>";
    try { await load(); run(); } catch { hits.innerHTML = "<p>The search index did not load. Check your connection, then open Search again.</p>"; }
  };
  document.addEventListener("click", e => {
    const t = e.target.closest("[data-search],[data-try],[data-facet],[data-h]");
    if (!t) return;
    if ("search" in t.dataset) openSearch();
    else if (t.dataset.try) { q.value = t.dataset.try; run(); q.focus(); }
    else if ("facet" in t.dataset) { facet = t.dataset.facet; run(); }
    else { try { sessionStorage.setItem("sl-hl", t.dataset.h); } catch { /* no highlight */ } }
  });
  let wait;
  q.oninput = () => { clearTimeout(wait); wait = setTimeout(() => { facet = ""; run(); }, 110); };
  dlg.addEventListener("click", e => { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener("keydown", e => {
    const links = $$("#hits a"), at = links.indexOf(document.activeElement);
    if (e.key === "ArrowDown" && links.length) { e.preventDefault(); links[Math.min(at + 1, links.length - 1)].focus(); }
    if (e.key === "ArrowUp" && at >= 0) { e.preventDefault(); at ? links[at - 1].focus() : q.focus(); }
    if (e.key === "Enter" && document.activeElement === q) { e.preventDefault(); links[0]?.focus(); }
  });
  document.addEventListener("keydown", e => {
    if (dlg.open || e.target.closest?.("input,select,textarea")) return;
    if ((e.key === "/" && !e.ctrlKey && !e.metaKey) || (e.key.toLowerCase() === "k" && (e.ctrlKey || e.metaKey))) { e.preventDefault(); openSearch(); }
  });

  /* ------------------------------------------------------------ message */
  const ribbon = $("[data-save]");
  if (ribbon) {
    const me = { u: ribbon.dataset.slug, t: ribbon.dataset.title, s: ribbon.dataset.meta };
    const show = on => { ribbon.setAttribute("aria-pressed", on); $("span", ribbon).textContent = on ? "Saved" : "Save"; };
    show(store.get("sl-saved", []).some(x => x.u === me.u));
    ribbon.onclick = () => {
      const list = store.get("sl-saved", []), had = list.some(x => x.u === me.u);
      store.set("sl-saved", had ? list.filter(x => x.u !== me.u) : [me, ...list]);
      show(!had);
    };
    store.set("sl-recent", [me, ...store.get("sl-recent", []).filter(x => x.u !== me.u)].slice(0, 8));

    const secs = $$(".sec"), all = $("[data-expand]");
    const prefs = store.get("sl-open", {});  // sections someone opens or closes stay that way on the next message
    for (const s of secs) if (s.dataset.kind in prefs) s.open = prefs[s.dataset.kind];
    const label = () => (all.textContent = secs.every(s => s.open) ? "Close all" : "Open all");
    for (const s of secs) {
      $("summary", s).addEventListener("click", () => setTimeout(() => { prefs[s.dataset.kind] = s.open; store.set("sl-open", prefs); }));
      s.addEventListener("toggle", label);
    }
    label();
    all.onclick = () => { const to = !secs.every(s => s.open); for (const s of secs) s.open = to; };
    const reveal = () => {
      const t = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
      if (t && t.matches(".sec")) { t.open = true; t.scrollIntoView(); }
    };
    addEventListener("hashchange", reveal);
    $$(".rail a").forEach(a => a.addEventListener("click", () => { if (a.hash === location.hash) reveal(); }));

    let words = null;
    try { words = sessionStorage.getItem("sl-hl"); sessionStorage.removeItem("sl-hl"); } catch { /* none */ }
    reveal();
    if (words) {
      const re = rx(words.split("|")), where = document.getElementById(location.hash.slice(1)) || $("article");
      const walk = document.createTreeWalker(where, NodeFilter.SHOW_TEXT), nodes = [];
      while (walk.nextNode()) nodes.push(walk.currentNode);
      for (const n of nodes) {
        const parts = n.data.split(re);
        if (parts.length < 2) continue;
        const f = document.createDocumentFragment();
        parts.forEach((p, i) => { if (i % 2) { const m = document.createElement("mark"); m.textContent = p; f.append(m); } else f.append(p); });
        n.replaceWith(f);
      }
      const marks = $$("mark", where), full = words.replace(/\|/g, " ");
      const best = marks.find(m => fold(m.closest("li,p")?.textContent || "").includes(full)) || marks[0];
      best?.scrollIntoView({ block: "center" });
    }

    const spy = new IntersectionObserver(es => {
      for (const e of es) $(`.rail a[href="#${e.target.id}"]`)?.classList.toggle("here", e.isIntersecting);
    }, { rootMargin: "-15% 0px -80% 0px" });
    secs.forEach(s => spy.observe(s));

    $$("[data-size]").forEach(b => (b.onclick = () => {
      const now = parseFloat(getComputedStyle(doc).getPropertyValue("--read")) || 1.125;
      const next = Math.min(1.7, Math.max(.95, now + b.dataset.size * .1)).toFixed(3) + "rem";
      doc.style.setProperty("--read", next); store.set("sl-size", next);
    }));
    $("[data-copy]").onclick = e => copy(location.href.split("#")[0], e.target);
    $("[data-print]").onclick = () => print();
    let was = [];
    addEventListener("beforeprint", () => { was = secs.map(s => s.open); secs.forEach(s => (s.open = true)); });
    addEventListener("afterprint", () => secs.forEach((s, i) => (s.open = was[i])));
    $("[data-passages]")?.addEventListener("click", e => { $(".passages").classList.add("all"); e.target.remove(); });
    $$(".quotes .text li").forEach(li => {
      const words = li.textContent.trim(), b = document.createElement("button");
      b.className = "cp"; b.textContent = "Copy"; b.setAttribute("aria-label", "Copy this quote");
      b.onclick = () => copy(`${words}\n${me.s ? me.s + ", " : ""}${me.t}`, b);
      li.append(b);
    });
  }

  /* ------------------------------------------------------------- listen */
  const audio = $(".listen audio");
  if (audio) {
    const key = "sl-at-" + audio.dataset.slug, note = $(".listen p"), speed = $("[data-speed]");
    const clock = t => { const h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60, s = String(Math.floor(t % 60)).padStart(2, "0"); return h ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`; };
    const say = t => { note.textContent = t; note.hidden = !t; };
    let at = +store.get(key, 0) || 0, last = 0;
    if (at) say(`Play picks up where you stopped, at ${clock(at)}.`);
    // the file loads only on play, so the place is restored once its length is known
    audio.addEventListener("loadedmetadata", () => { if (at && at < audio.duration - 5) audio.currentTime = at; at = 0; audio.playbackRate = +speed.value; });
    audio.addEventListener("playing", () => say(""));
    const keep = () => { if (audio.currentTime > 10 && !audio.ended) store.set(key, Math.floor(audio.currentTime)); };
    audio.addEventListener("timeupdate", () => { if (Math.abs(audio.currentTime - last) > 5) { last = audio.currentTime; keep(); } });
    audio.addEventListener("pause", keep);
    audio.addEventListener("ended", () => store.set(key, 0));
    audio.addEventListener("error", () => say("The recording did not load. Check your connection, then reload the page."));
    const saved = String(store.get("sl-speed", 1));
    if ([...speed.options].some(o => o.value === saved)) speed.value = saved;
    speed.onchange = () => { audio.playbackRate = +speed.value; store.set("sl-speed", +speed.value); };
    $$("[data-skip]").forEach(b => (b.onclick = () => { if (audio.readyState) audio.currentTime = Math.max(0, Math.min(audio.duration, audio.currentTime + +b.dataset.skip)); }));
    if ("mediaSession" in navigator) navigator.mediaSession.metadata = new MediaMetadata({ title: ribbon.dataset.title, artist: ribbon.dataset.meta, album: "Sermon Library" });
  }

  /* --------------------------------------------------------------- home */
  const yours = $("#yours");
  if (yours) {
    const saved = store.get("sl-saved", []), recent = store.get("sl-recent", []).filter(r => !saved.some(s => s.u === r.u)).slice(0, saved.length ? 2 : 4);
    if (saved.length || recent.length) {
      const li = (x, c) => `<li class="${c}"><a href="${noteUrl(encodeURIComponent(x.u))}">${esc(x.t)}<small>${c ? "Saved" : "Opened recently"}</small></a></li>`;
      yours.innerHTML = `<h2>Your place</h2><ul>${saved.map(x => li(x, "saved")).join("")}${recent.map(x => li(x, "")).join("")}</ul>`;
      yours.hidden = false;
    }
    const qs = JSON.parse($("#quotes").textContent);
    let i = Math.floor(Date.now() / 864e5) % qs.length;
    const say = () => { const [t, s, m, u] = qs[i]; $("#quote").innerHTML = `“${esc(t)}”<cite>${s ? esc(s) + ", " : ""}<a href="${noteUrl(u, "memorable-quotes")}">${esc(m)}</a></cite>`; };
    say();
    $("#another").onclick = () => { i = (i + 1 + Math.floor(Math.random() * (qs.length - 1))) % qs.length; say(); };
  }

  /* ----------------------------------------------------------- messages */
  const form = $("#filters");
  if (form) {
    const f = { title: $("#f-title"), speaker: $("#f-speaker"), year: $("#f-year"), book: $("#f-book") };
    const rows = $$(".month li").map(li => ({ li, t: fold($("strong", li).textContent), d: li.dataset }));
    const apply = save => {
      const words = fold(f.title.value).split(/\s+/).filter(Boolean);
      let n = 0;
      for (const r of rows) {
        const ok = words.every(w => r.t.includes(w)) && ["speaker", "year", "book"].every(k => !f[k].value || r.d[k].split("|").includes(f[k].value));
        r.li.hidden = !ok; n += ok;
      }
      $$(".month").forEach(m => (m.hidden = !$("li:not([hidden])", m)));
      $("#count").textContent = n === rows.length ? `${n} messages, newest first` : `${n} of ${rows.length} messages`;
      $(".empty").hidden = n > 0;
      if (save) history.replaceState(null, "", "#" + Object.entries(f).filter(([, e]) => e.value).map(([k, e]) => `${k}=${encodeURIComponent(e.value)}`).join("&"));
    };
    const fromHash = () => { const p = new URLSearchParams(location.hash.slice(1)); for (const k in f) f[k].value = p.get(k) || ""; apply(); };
    form.oninput = () => apply(true);
    form.onsubmit = e => e.preventDefault();
    form.onreset = () => setTimeout(() => apply(true));
    addEventListener("hashchange", fromHash);
    fromHash();
  }

  /* ---------------------------------------------------------- scripture */
  const every = $("#all-books");
  if (every) {
    const pick = first => {
      const id = location.hash.slice(1), hit = $$(".book").some(b => b.id === id);
      $$(".book").forEach(b => (b.hidden = hit && b.id !== id));
      $$(".spine").forEach(s => s.classList.toggle("on", hit && s.dataset.book === id));
      every.hidden = !hit;
      if (hit && (first === true || innerWidth < 860)) requestAnimationFrame(() => every.scrollIntoView());
    };
    $$("a.spine").forEach(a => a.addEventListener("click", e => { e.preventDefault(); history.replaceState(null, "", "#" + a.dataset.book); pick(); }));
    every.onclick = () => { history.replaceState(null, "", location.pathname); pick(); };
    addEventListener("hashchange", pick);
    pick(true);
  }
})();
