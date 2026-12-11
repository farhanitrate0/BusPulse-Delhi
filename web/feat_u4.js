// Feature U4: "Next bus" panel on the selected trip (live buses to the first boarding stop, "leave in X min").
// Reads the page's own globals (last, selected, when, map) and adds a panel to the selected option card.
(function(){
  const REFRESH_MS=30000;
  const css=document.createElement("link"); css.rel="stylesheet"; css.href="/feat_u4.css?v=1211p1"; document.head.appendChild(css);
  let cur=null, data=null, layer=null, busy=false;
  const E=s=>String(s==null?"":s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
  const G=n=>{try{return eval(n);}catch(e){return undefined;}};   // top-level let/const of index.html

  function target(){
    const j=G("last"), sel=G("selected")||0;
    if(!j||!j.options||!j.options[sel]||G("when")!=="now") return null;
    const o=j.options[sel]; let reach=0;
    for(const l of o.legs){
      if(l.type==="walk"){reach+=l.duration_s||0;continue;}
      if(l.type!=="bus"||l.pattern==null||!l.board_stop) return null;
      return {key:[l.pattern,l.board_stop.stop_id,Math.round(reach)].join("|"),pattern:l.pattern,
              stop_id:l.board_stop.stop_id,stop:l.board_stop.name,route:l.route,reach:reach,wait_s:l.wait_s||0};
    }
    return null;
  }
  function mapLayer(){
    const m=G("map"); if(!m||!window.L) return null;
    if(!layer) layer=window.L.layerGroup().addTo(m);
    return layer;
  }
  function stopsTxt(n){return n===0?"is at the stop":n===1?"is 1 stop away":`is ${n} stops away`;}
  function html(){
    const tg=cur; if(!tg) return "";
    const head=`<div class="u4-h"><span class="u4-live"></span>Next bus <b>${E(tg.route)}</b> at ${E(tg.stop)}</div>`;
    if(!data) return head+`<div class="u4-gray">Checking live buses...</div>`;
    const bs=(data.buses||[]).slice(0,3);
    if(data.mode==="off"||data.error||!bs.length){
      const every=Math.max(1,Math.round(2*tg.wait_s/60));
      const why=data.mode==="off"||data.error?"Live feed not available":"No live bus seen";
      return head+`<div class="u4-gray">${why}; buses come about every ${every} min.</div>`;
    }
    const first=bs[0], next=bs.find(b=>b.leave_in_min>=0);
    let big, cls="";
    if(first.leave_in_min<0){
      cls=" miss";
      big=next?`You will miss this one, next in ${Math.max(1,Math.round(next.eta_min))} min`
              :"You will miss this one, no later bus seen yet";
    } else big=first.leave_in_min<=1?"Leave now":`Leave in ${first.leave_in_min} min`;
    const sub=first.leave_in_min<0&&next?`<div class="u4-sub">For that bus: ${next.leave_in_min<=1?"leave now":"leave in "+next.leave_in_min+" min"}</div>`:"";
    const rows=bs.map(b=>`<li class="${b.leave_in_min<0?"gone":""}">Bus <b>${E(b.bus_id)}</b> ${b.stops_away===0&&b.eta_s<60?"is at the stop now":stopsTxt(b.stops_away)+", arrives in ~"+Math.max(1,Math.round(b.eta_min))+" min"}</li>`).join("");
    const walk=Math.round(tg.reach/60);
    return head+`<div class="u4-big${cls}">${big}</div>${sub}<ul class="u4-list">${rows}</ul>`+
      `<div class="u4-foot">${walk?`Includes ${walk} min walk to the stop. `:""}${data.mode==="gtfs-rt"?"Live bus GPS":"Replay day (no live feed)"}, updated ${E(data.time)}. Refreshes every 30 s.</div>`;
  }
  function draw(){
    const card=document.querySelector("#results .opt.sel")||document.querySelector("#results .opt");
    let p=document.getElementById("u4panel");
    if(!cur||!card){ if(p) p.remove(); const ly=mapLayer(); if(ly) ly.clearLayers(); window.U4yourId=null; return; }
    if(!p||p.parentNode!==card){ if(p) p.remove(); p=document.createElement("div"); p.id="u4panel";
      p.onclick=e=>e.stopPropagation(); const h=card.querySelector(".opt-h"); card.insertBefore(p,h?h.nextSibling:card.firstChild); }
    p.innerHTML=html();
    const ly=mapLayer(); if(!ly) return; ly.clearLayers();
    const bs=((data&&data.buses)||[]).slice(0,3);
    // "your bus": the first one you can still catch; it gets a pulsing glow and a label (3D reads window.U4yourId)
    const mine=bs.find(b=>b.leave_in_min>=0)||null;
    window.U4yourId=mine?String(mine.bus_id):null;
    bs.forEach(b=>{
      if(b===mine){
        const eta=Math.max(1,Math.round(b.eta_min));
        window.L.marker([b.lat,b.lon],{zIndexOffset:900,keyboard:false,icon:window.L.divIcon({className:"",iconSize:[0,0],
          html:`<div class="u4you"><i class="u4ring"></i><i class="u4ring r2"></i><i class="u4core"></i><b class="u4tag">Your bus · ${E(cur.route)} · ${eta} min</b></div>`})})
          .bindTooltip(`${E(cur.route)} · bus ${E(b.bus_id)} · ${b.stops_away} stops away · ~${eta} min`,{direction:"top",offset:[0,-30]}).addTo(ly);
      } else window.L.circleMarker([b.lat,b.lon],{radius:6,color:"#fff",weight:2,fillColor:b.leave_in_min<0?"#9aa0a6":"#e8590c",fillOpacity:.9})
        .bindTooltip(`${E(cur.route)} · ${E(b.bus_id)} · ~${Math.max(1,Math.round(b.eta_min))} min`,{direction:"top"}).addTo(ly);
    });
  }
  async function refresh(){
    if(!cur||busy) return; busy=true; const k=cur.key;
    try{
      const q=`/live/next_bus?pattern=${encodeURIComponent(cur.pattern)}&stop_id=${encodeURIComponent(cur.stop_id)}&reach_s=${Math.round(cur.reach)}`;
      const r=await fetch(q); const j=await r.json();
      if(cur&&cur.key===k){ data=r.ok?j:{error:true,buses:[]}; }
    }catch(e){ if(cur&&cur.key===k) data={error:true,buses:[]}; }
    busy=false; draw();
  }
  function onResults(){
    const tg=target();
    if(!tg){ cur=null; data=null; draw(); return; }
    if(!cur||cur.key!==tg.key){ cur=tg; data=null; draw(); refresh(); } else draw();
  }
  function init(){
    const res=document.getElementById("results"); if(!res) return;
    new MutationObserver(onResults).observe(res,{childList:true});
    setInterval(refresh,REFRESH_MS);
    onResults();
  }
  if(document.readyState==="loading") document.addEventListener("DOMContentLoaded",init); else init();
})();
