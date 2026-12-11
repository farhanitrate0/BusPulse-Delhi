// U3: "Traffic now vs usual" pill on each trip card (live bus speeds vs the usual October model).
(function () {
  if (typeof render !== "function") return;
  const st = document.createElement("style");
  st.textContent = `
.u3p{display:inline-flex;align-items:center;gap:5px;padding:2px 9px;border-radius:999px;font-size:12.5px;font-weight:600;
 line-height:20px;white-space:nowrap;cursor:help;border:1px solid transparent}
.u3p .u3d{width:7px;height:7px;border-radius:50%;background:currentColor;flex:none}
.u3p.normal{background:#e6f4ea;color:#1a7f37;border-color:#b7dfc2}
.u3p.slower{background:#fff4e0;color:#9a5b00;border-color:#f2d199}
.u3p.heavy{background:#fde8e8;color:#b42318;border-color:#f5b5b0}
.u3p.faster{background:#e7f0fd;color:#1d5bbf;border-color:#b8cff5}
.u3p.none{background:#f1f3f5;color:#5f6b76;border-color:#dde2e6}
[data-theme="dark"] .u3p.normal{background:#163223;color:#7fd99a}
[data-theme="dark"] .u3p.slower{background:#3a2a0d;color:#f3c26b}
[data-theme="dark"] .u3p.heavy{background:#3d1714;color:#ff9b91}
[data-theme="dark"] .u3p.faster{background:#14284a;color:#93b8f5}
[data-theme="dark"] .u3p.none{background:#262c31;color:#aab4bd}`;
  document.head.appendChild(st);

  const cache = new Map();   // legs key -> {at, data}
  const TTL = 60000;
  const mins = s => Math.max(1, Math.round(Math.abs(s) / 60));
  const escH = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const rn = r => String(r).replace(/\s*(UP|DOWN|DN)$/i, "");

  function legsKey(o) {
    return (o.legs || []).filter(l => l.type === "bus" && l.pattern != null && l.board_stop && l.alight_stop)
      .map(l => `${l.pattern}:${l.board_stop.stop_id}:${l.alight_stop.stop_id}`).join(";");
  }

  function pill(d) {
    let cls = "none", txt = "No live buses on this route right now";
    if (d && d.mode !== "gtfs-rt") d = Object.assign({}, d, {status: "none", legs: []});   // replayed or no feed: never show as live
    if (d && d.status && d.status !== "none") {
      cls = d.status;
      const m = mins(d.extra_s || 0);
      txt = cls === "heavy" ? `Heavy traffic: +${m} min` : cls === "slower" ? `Slower than usual: +${m} min`
        : cls === "faster" ? `Faster than usual: -${m} min` : "Traffic normal";
    }
    const tip = [];
    if (d && d.status && d.status !== "none") {
      tip.push(`Live buses in the last 15 min vs the usual time at this hour (${d.time}).`);
      (d.legs || []).forEach(L => {
        if (L.status === "none") tip.push(`Bus ${rn(L.route || "")}: no live buses on its stretches`);
        else tip.push(`Bus ${rn(L.route)}: ${Math.round(L.observed_s / 60)} min now vs ${Math.round(L.usual_s / 60)} min usual on ${L.stretches_live} of ${L.stretches} stretches with live buses`);
      });
      const w = d.worst;
      if (w && w.extra_s > 0) tip.push(`Worst stretch: ${w.from} to ${w.to}, ${Math.round(w.observed_s / 60 * 10) / 10} min now vs ${Math.round(w.usual_s / 60 * 10) / 10} min usual (${w.buses} bus${w.buses > 1 ? "es" : ""})`);
    } else {
      tip.push(d && d.mode === "off" ? "The live bus feed is not connected." : "No bus on this trip's stretches reported in the last 15 min, so the usual times are used.");
    }
    return `<span class="u3p ${cls}" title="${escH(tip.join("\n"))}"><span class="u3d"></span>${escH(txt)}</span>`;
  }

  function paint(i, d) {
    const card = document.querySelector(`.opt[data-i="${i}"]`);
    if (!card) return;
    const tags = card.querySelector(".tags") || card.querySelector(".opt-h");
    if (!tags) return;
    const old = tags.querySelector(".u3p");
    if (old) old.remove();
    tags.insertAdjacentHTML("afterbegin", pill(d));
  }

  async function get(key) {
    const c = cache.get(key);
    if (c && Date.now() - c.at < TTL) return c.data;
    let data = {status: "none", mode: "off"};
    try {
      const ctl = new AbortController();
      const tm = setTimeout(() => ctl.abort(), 6000);
      const r = await fetch(`/api/traffic_now?legs=${encodeURIComponent(key)}`, {signal: ctl.signal});
      clearTimeout(tm);
      if (r.ok) data = await r.json();
    } catch (e) { /* feed or server hiccup: show the gray pill */ }
    cache.set(key, {at: Date.now(), data});
    return data;
  }

  const orig = render;
  window.render = render = function (j) {
    const out = orig.apply(this, arguments);
    try {
      (j && j.options || []).forEach((o, i) => {
        const key = legsKey(o);
        if (!key) return;          // metro-only or walk-only option: no bus stretches
        const c = cache.get(key);
        if (c) paint(i, c.data);
        get(key).then(d => { if (typeof last === "undefined" || last === j) paint(i, d); });
      });
    } catch (e) { /* never break the planner */ }
    return out;
  };
})();
