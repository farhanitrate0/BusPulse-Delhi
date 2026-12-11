/* U2 benchmark explorer: "Test us vs Google".
   Static data: /feat_u2_bench.json (built by explore/feat_u2_build.py from share/benchmark_294_*.csv).
   Adds a tab at runtime; open directly with the URL hash #bench. Does not change existing behaviour. */
(function () {
  "use strict";
  const $u = id => document.getElementById(id);
  const e = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const TABS = ["plan", "ops", "acc", "about"];
  let DATA = null, cur = null, curDay = 0;

  const css = document.createElement("link");
  css.rel = "stylesheet"; css.href = "/feat_u2.css?v=1211p1"; document.head.appendChild(css);

  function build() {
    const tabs = document.querySelector(".tabs"), acc = $u("acc");
    if (!tabs || !acc || $u("tab-u2")) return;
    const b = document.createElement("button");
    b.id = "tab-u2"; b.className = "u2tab"; b.textContent = "Test us vs Google";
    b.onclick = () => openBench();
    tabs.appendChild(b);
    TABS.forEach(k => { const tb = $u("tab-" + k); if (tb) tb.addEventListener("click", closeBench); });

    const sec = document.createElement("section");
    sec.id = "u2"; sec.className = "hide";
    sec.innerHTML = `
      <div class="card">
        <div class="u2title">Test us vs Google</div>
        <div class="small">Average error against the real door-to-door time measured from bus GPS on the same day.</div>
        <div class="u2sum" id="u2-sum"><div class="small">Loading...</div></div>
        <div class="small" id="u2-sumnote" style="margin-top:6px"></div>
      </div>
      <div class="card">
        <input class="u2search" id="u2-q" placeholder="Search a stop, e.g. Kalkaji" aria-label="Search trips">
        <label class="u2filter"><input type="checkbox" id="u2-real" checked> Only trips checked on real buses</label>
        <div class="small" id="u2-count"></div>
        <div class="u2list" id="u2-list" role="listbox"></div>
      </div>
      <div class="card hide" id="u2-detail"></div>`;
    acc.parentNode.insertBefore(sec, acc.nextSibling);
    $u("u2-q").addEventListener("input", renderList);
    $u("u2-real").addEventListener("change", renderList);
  }

  function openBench() {
    TABS.forEach(k => { $u(k)?.classList.add("hide"); $u("tab-" + k)?.classList.remove("on"); });
    $u("u2").classList.remove("hide"); $u("tab-u2").classList.add("on");
    if (location.hash !== "#bench") history.replaceState(null, "", location.pathname + location.search + "#bench");
    load();
  }
  function closeBench() {
    $u("u2")?.classList.add("hide"); $u("tab-u2")?.classList.remove("on");
    if (location.hash === "#bench") history.replaceState(null, "", location.pathname + location.search);
  }

  function load() {
    if (DATA) return;
    fetch("/feat_u2_bench.json?v=1211p1").then(r => r.json()).then(j => {
      DATA = j.trips || [];
      DATA.forEach(t => { t.checked = t.days.some(d => d.real); });
      renderSummary(); renderList();
      const first = DATA.find(t => t.checked); if (first) select(first);
    }).catch(() => { $u("u2-sum").innerHTML = '<div class="small">Could not load the benchmark data.</div>'; });
  }

  const pe = (v, real) => (v - real) / real * 100;
  function renderSummary() {
    const rows = []; DATA.forEach(t => t.days.forEach(d => { if (d.real) rows.push(d); }));
    const mape = k => rows.reduce((s, d) => s + Math.abs(pe(d[k], d.real)), 0) / rows.length;
    const m = {ours: mape("ours"), google: mape("google"), tt: mape("tt")};
    const best = Object.keys(m).reduce((a, k) => m[k] < m[a] ? k : a, "ours");
    const tile = (k, name) => `<div class="u2stat${k === best ? " best" : ""}"><b>${m[k].toFixed(1)}%</b><span>${name}</span></div>`;
    $u("u2-sum").innerHTML = tile("ours", "BusPulse") + tile("google", "Google Maps") + tile("tt", "Timetable");
    const win = rows.filter(d => Math.abs(d.ours - d.real) < Math.abs(d.google - d.real)).length;
    const med = k => { const a = rows.map(d => Math.abs(pe(d[k], d.real))).sort((x, y) => x - y), n = a.length;
      return n % 2 ? a[(n - 1) / 2] : (a[n / 2 - 1] + a[n / 2]) / 2; };
    $u("u2-sumnote").textContent = `Median error: BusPulse ${med("ours").toFixed(1)}%, Google Maps ${med("google").toFixed(1)}%, timetable ${med("tt").toFixed(1)}%. ` +
      `${rows.length} trips timed on real buses (${new Set(rows.map(d => d.day)).size} days). ` +
      `BusPulse was closer than Google Maps on ${win} of them.`;
  }

  function renderList() {
    if (!DATA) return;
    const q = $u("u2-q").value.trim().toLowerCase(), only = $u("u2-real").checked;
    const list = DATA.filter(t => (!only || t.checked) && (!q || (t.o + " " + t.d).toLowerCase().includes(q)));
    $u("u2-count").textContent = `${list.length} of ${DATA.length} trips`;
    const box = $u("u2-list"); box.innerHTML = "";
    list.forEach(t => {
      const r = document.createElement("div");
      r.className = "u2row" + (t === cur ? " on" : ""); r.setAttribute("role", "option");
      const days = t.days.filter(d => d.real).map(d => d.day.slice(5)).join(", ");
      r.innerHTML = `<div class="u2od">${e(t.o)} &rarr; ${e(t.d)}${t.checked ? '<span class="u2tag">real bus</span>' : ""}</div>` +
        `<div class="u2meta">${e(t.time)}<br>${days ? e(days) : e(t.wd)}</div>`;
      r.onclick = () => select(t);
      box.appendChild(r);
    });
  }

  function select(t) {
    cur = t; curDay = Math.max(0, t.days.findIndex(d => d.real));
    renderList(); renderDetail();
  }

  function bar(label, v, real, color, txt) {
    const max = Math.max(...barVals) * 1.05;
    let err = "";
    if (real && label !== "Real buses") {
      const p = pe(v, real), a = Math.abs(p);
      err = `<span class="u2err ${a <= 15 ? "good" : a <= 30 ? "mid" : "bad"}">${p >= 0 ? "+" : ""}${p.toFixed(0)}% vs real</span>`;
    } else if (label === "Real buses") err = '<span class="u2err" style="color:var(--ink3)">measured</span>';
    return `<div class="u2bar"><div class="u2lab">${label}</div><div class="u2track">` +
      `<div class="u2fill" style="width:${(v / max * 100).toFixed(1)}%;background:${color};color:${txt || "#fff"}">${Math.round(v)} min</div></div>${err}</div>`;
  }
  let barVals = [1];

  function renderDetail() {
    const t = cur, box = $u("u2-detail"); box.classList.remove("hide");
    const d = t.days[curDay] || null, real = d && d.real;
    const v = d ? {ours: d.ours, google: d.google, tt: d.tt} : {ours: t.ours, google: t.google, tt: t.tt};
    barVals = [v.ours, v.google, v.tt].concat(real ? [real] : []);
    let h = `<div class="u2title">${e(t.o)} &rarr; ${e(t.d)}</div>` +
      `<div class="small">Leaving ${e(t.time)} · BusPulse route ${e(t.routes)} · estimate ${Math.round(t.ours)} min</div>` +
      `<div class="small" title="A safety window, not a guess: it includes how long you may wait for a bunched bus">On 9 of 10 days: ${Math.round(t.low)} to ${Math.round(t.high)} min</div>`;
    if (t.days.length) {
      h += '<div class="u2days">' + t.days.map((x, i) =>
        `<button class="chip${i === curDay ? " on" : ""}" data-i="${i}">${e(x.day)}${x.real ? "" : " (ride only)"}</button>`).join("") + "</div>";
    }
    h += '<div class="u2bars">';
    if (real) h += bar("Real buses", real, real, "var(--ink)", "var(--card)");
    h += bar("BusPulse", v.ours, real, "var(--brand)") + bar("Google Maps", v.google, real, "var(--ride)") +
      bar("Timetable", v.tt, real, "var(--ink3)") + "</div>";
    if (!d) h += '<div class="u2note">Not yet checked on a real bus. Bars show the three estimates only.</div>';
    else if (!real) h += `<div class="u2note">No full door-to-door time on this day. Bus ride only: real ${Math.round(d.ride)} min, BusPulse ${Math.round(d.ours_ride)} min.</div>`;
    else h += `<div class="u2note">Real time: walk + wait + ride from ${d.runs} bus run${d.runs === 1 ? "" : "s"} seen in the live GPS feed on ${e(d.day)}. Bus ride alone: real ${Math.round(d.ride)} min, BusPulse ${Math.round(d.ours_ride)} min.</div>`;
    h += '<button class="u2go" id="u2-go">Plan this trip</button>';
    box.innerHTML = h;
    box.querySelectorAll(".u2days .chip").forEach(c => c.onclick = () => { curDay = +c.dataset.i; renderDetail(); });
    $u("u2-go").onclick = () => planTrip(t, d);
  }

  function planTrip(t, d) {
    let date = d ? d.day : null;
    if (!date) { // next weekday matching the lookup day
      const want = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"].indexOf(t.wd);
      const x = new Date(); x.setDate(x.getDate() + ((want - x.getDay() + 7) % 7));
      date = x.getFullYear() + "-" + String(x.getMonth() + 1).padStart(2, "0") + "-" + String(x.getDate()).padStart(2, "0");
    }
    closeBench();
    if (typeof showTab === "function") showTab("plan");
    try {
      if ($u("depart")) {
        when = "pick"; $u("depart").value = date + "T" + t.time;
        document.querySelectorAll("#when-chips .chip").forEach(x => x.classList.toggle("on", x.dataset.w === "pick"));
        $u("pickwrap")?.classList.remove("hide");
      }
    } catch (_) { /* planner time picker not available: plan for now */ }
    sel.from = t.o; sel.to = t.d; $u("from").value = t.o; $u("to").value = t.d;
    if (typeof plan === "function") plan();
  }

  function init() {
    build();
    if (location.hash === "#bench") openBench();
    window.addEventListener("hashchange", () => { if (location.hash === "#bench") openBench(); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
