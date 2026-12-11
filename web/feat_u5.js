/* U5: route reliability grade A-E next to route names on result cards, plus a small top/bottom list. */
(function () {
  const css = document.createElement("link");
  css.rel = "stylesheet"; css.href = "/feat_u5.css?v=1211p1"; document.head.appendChild(css);
  let G = null;
  const base = r => String(r).replace(/\s*(UP|DOWN|DN)$/i, "") || String(r);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));

  function chip(name, r) {
    const s = document.createElement("span");
    s.className = "u5-chip u5-" + r.g;
    s.textContent = r.g;
    s.title = `Reliability ${r.g} (${r.s}/100) for ${name}\n- ` + r.why.join("\n- ") + "\nClick for details";
    s.style.cursor = "pointer";
    s.addEventListener("click", e => { e.stopPropagation(); location.href = "/reliability?route=" + encodeURIComponent(name); });
    return s;
  }

  function find(txt) {
    const w = txt.trim().split(/\s+/);
    for (let i = 0; i < w.length; i++) {          // drop leading words ("Ride", translations) until a route matches
      const k = w.slice(i).join(" ");
      if (G[k]) return k;
      if (G[base(k)]) return base(k);
    }
    return null;
  }

  function tag(root) {
    if (!G) return;
    // trip-card slots (index.html puts one per bus route on each result card): "Bus 425 · B" reliability grade
    root.querySelectorAll(".u5slot:not([data-u5])").forEach(s => {
      s.dataset.u5 = "1";
      const k = find(s.dataset.route || "");
      if (!k) { s.remove(); return; }
      s.className = "u5slot u5-card";
      s.innerHTML = `<span class="u5-lbl">${esc(base(k))} reliability</span>`;
      s.appendChild(chip(k, G[k]));
    });
    root.querySelectorAll(".step .sic.bus + div > b:first-child:not([data-u5])").forEach(b => {
      b.dataset.u5 = "1";
      const k = find(b.textContent);
      if (k) b.after(chip(k, G[k]));
    });
  }

  function panel() {
    // desktop: a button in the map's right-hand column, between 3D and the light/dark toggle
    const tools = document.querySelector(".maptools"), theme = document.getElementById("themebtn");
    if (innerWidth > 860 && tools && theme) {
      const b = document.createElement("button");
      const hi = () => { try { return (0, eval)("LANG") === "hi"; } catch (e) { return false; } };
      b.id = "u5-tool"; b.type = "button"; b.title = hi() ? "रूट भरोसा A से E" : "Route reliability A to E";
      b.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/></svg><t>${hi() ? "भरोसा" : "Reliability"}</t>`;
      // follow the language switch
      document.getElementById("lang-en")?.addEventListener("click", () => setTimeout(() => { b.querySelector("t").textContent = "Reliability"; }, 0));
      document.getElementById("lang-hi")?.addEventListener("click", () => setTimeout(() => { b.querySelector("t").textContent = "भरोसा"; }, 0));
      b.onclick = () => { location.href = "/reliability"; };
      tools.insertBefore(b, theme);
      return;
    }
    const full = Object.entries(G).filter(([, r]) => r.why.length === 2).sort((a, b) => b[1].s - a[1].s);
    const row = ([k, r]) => `<li><span class="u5-chip u5-${r.g}">${r.g}</span><b>${esc(k)}</b> <span class="u5-why">${esc(r.why.join(". "))}</span></li>`;
    const box = document.createElement("div");
    box.id = "u5-panel";
    box.innerHTML = `<button id="u5-btn" type="button">Route reliability A to E</button>
      <div id="u5-body" hidden><div class="u5-h">Most reliable routes</div><ul>${full.slice(0, 5).map(row).join("")}</ul>
      <div class="u5-h">Least reliable routes</div><ul>${full.slice(-5).reverse().map(row).join("")}</ul>
      <div class="u5-note">From October bus GPS: how much ride time varies (half the score) and how even the gaps between buses are (other half). A is the best fifth of routes, E the worst fifth.</div></div>`;
    const host = (innerWidth <= 860 && document.getElementById("plan")) || document.body;  // phone: inside the sheet, not floating
    if (host !== document.body) box.classList.add("u5-in");
    host.appendChild(box);
    if (new URLSearchParams(location.search).get("u5") === "1") box.querySelector("#u5-body").hidden = false;
    // the full explanation lives on its own page now (web/reliability.html)
    box.querySelector("#u5-btn").onclick = () => { location.href = "/reliability"; };
  }

  fetch("/feat_u5_grades.json?v=1211p1").then(r => r.json()).then(j => {
    G = j.routes;
    tag(document.body);
    new MutationObserver(() => tag(document.body)).observe(document.body, {childList: true, subtree: true});
    panel();
  }).catch(() => {});
})();
