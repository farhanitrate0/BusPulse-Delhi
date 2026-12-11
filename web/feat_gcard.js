/* G-card: on the selected trip card, show Google Maps' time next to ours (and what real buses took)
   when the trip is one of the 294 trips in our Google benchmark (web/feat_u2_bench.json).
   Self-contained: watches #results, adds one line to .opt.sel. Never throws; no match -> nothing. */
(function(){
  var CSS=".gc-row{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;margin:8px 0 2px;padding:6px 10px;"+
    "border-radius:10px;background:rgba(95,149,236,.08);border:1px solid rgba(95,149,236,.22);font-size:12.5px;line-height:1.35;color:inherit}"+
    ".gc-row .gc-i{display:inline-flex;align-items:center;gap:5px;white-space:nowrap}"+
    ".gc-row .gc-dot{width:8px;height:8px;border-radius:50%;background:#5f95ec;flex:none}"+
    ".gc-row .gc-g b{color:#3b74d6}.gc-row .gc-o b{color:#2e8a5a}.gc-row .gc-r b{color:inherit}"+
    ".gc-row .gc-sep{opacity:.45}"+
    "html[data-theme=\"dark\"] .gc-row{background:rgba(95,149,236,.12);border-color:rgba(95,149,236,.32)}"+
    "html[data-theme=\"dark\"] .gc-row .gc-g b{color:#8fb5f3}html[data-theme=\"dark\"] .gc-row .gc-o b{color:#5cc58e}"+
    "@media (max-width:860px){.gc-row{font-size:12px;gap:2px 8px;padding:5px 8px}.gc-row .gc-sep{display:none}}";
  try{var st=document.createElement("style");st.textContent=CSS;document.head.appendChild(st);}catch(e){}
  var B=null, loading=false;
  function norm(s){return String(s==null?"":s).toLowerCase().replace(/\s+/g," ").trim();}
  function g(name){try{return (0,eval)("typeof "+name+"!=='undefined'?"+name+":null");}catch(e){return null;}}
  function isHi(){var l=g("LANG")||document.documentElement.lang||"";return String(l).slice(0,2)==="hi";}
  function names(){
    var s=g("sel")||window.sel||{}, f=document.getElementById("from"), t=document.getElementById("to");
    var fr=s.from, to=s.to;
    if(fr&&typeof fr==="object") fr=fr.name; if(to&&typeof to==="object") to=to.name;
    return {from:norm(fr||(f&&f.value)), to:norm(to||(t&&t.value))};
  }
  function option(){
    var L=g("last"), i=g("selected");
    if(L&&L.options&&L.options.length) return {j:L,o:L.options[(i==null?0:i)]||L.options[0]};
    return null;
  }
  function mins(x){ // "HH:MM" or ISO -> minutes of day
    if(!x) return null; var m=/(\d{1,2}):(\d{2})/.exec(String(x).replace(/^\d{4}-\d\d-\d\d[T ]?/,""));
    if(m) return (+m[1])*60+(+m[2]);
    var d=new Date(x); return isNaN(d)?null:d.getHours()*60+d.getMinutes();
  }
  function candidates(){
    var n=names(), O=[n.from], D=[n.to], ob=option();
    if(ob){
      if(ob.j.from&&ob.j.from.name) O.push(norm(ob.j.from.name));
      if(ob.j.to&&ob.j.to.name) D.push(norm(ob.j.to.name));
      var rides=(ob.o.legs||[]).filter(function(l){return l.type==="bus"||l.type==="metro";});
      if(rides.length){
        if(rides[0].board_stop) O.push(norm(rides[0].board_stop.name));
        if(rides[rides.length-1].alight_stop) D.push(norm(rides[rides.length-1].alight_stop.name));
      }
    }
    var dep=null;
    if(ob){dep=mins(ob.o.depart)||((ob.o.legs||[])[0]&&mins(ob.o.legs[0].depart));}
    if(dep==null){var now=new Date();dep=now.getHours()*60+now.getMinutes();}
    return {O:O.filter(Boolean),D:D.filter(Boolean),dep:dep};
  }
  function match(){
    if(!B||!B.length) return null;
    var c=candidates(), best=null, bd=1e9;
    B.forEach(function(t){
      if(c.O.indexOf(norm(t.o))<0||c.D.indexOf(norm(t.d))<0) return;
      var m=mins(t.time); var d=m==null?0:Math.abs(m-c.dep); d=Math.min(d,1440-d);
      if(d<bd){bd=d;best=t;}
    });
    return best;
  }
  function realAvg(t){
    var r=(t.days||[]).map(function(x){return x.real;}).filter(function(v){return v!=null&&isFinite(v);});
    return r.length?r.reduce(function(a,b){return a+b;},0)/r.length:null;
  }
  function html(t){
    var hi=isHi(), u=hi?" मिनट":" min", r=realAvg(t), sep='<span class="gc-sep">·</span>';
    var gl=hi?"Google Maps:":"Google Maps says", ol=hi?"BusPulse:":"BusPulse", rl=hi?"असली बसें:":"real buses took";
    var h='<span class="gc-i gc-g"><span class="gc-dot"></span>'+gl+' <b>'+Math.round(t.google)+u+'</b></span>'+sep+
          '<span class="gc-i gc-o">'+ol+' <b>'+Math.round(t.ours)+u+'</b></span>';
    if(r!=null) h+=sep+'<span class="gc-i gc-r">'+rl+' <b>'+Math.round(r)+u+'</b></span>';
    return h;
  }
  function paint(){
    try{
      var card=document.querySelector("#results .opt.sel"); if(!card||card.querySelector(".gc-row")) return;
      var t=match(); if(!t||t.google==null||t.ours==null) return;
      var w=document.createElement("div"); w.className="gc-row";
      w.title=(isHi()?"हमारी Google तुलना से: ":"From our Google benchmark: ")+t.o+" to "+t.d+", "+(t.wd||"")+" "+(t.time||"")+(t.routes?" ("+t.routes+")":"");
      w.innerHTML=html(t);
      w.addEventListener("click",function(ev){ev.stopPropagation();});
      var meta=card.querySelector(".meta");
      if(meta&&meta.parentNode===card) meta.parentNode.insertBefore(w,meta.nextSibling); else card.appendChild(w);
    }catch(e){}
  }
  function load(cb){
    if(B) return cb(); if(loading) return; loading=true;
    fetch("/feat_u2_bench.json?v=1211p2").then(function(r){return r.json();})
      .then(function(j){B=(j&&j.trips)||[];cb();}).catch(function(){loading=false;});
  }
  function start(){
    var r=document.getElementById("results"); if(!r) return;
    new MutationObserver(function(){if(r.querySelector(".opt.sel")) load(paint);}).observe(r,{childList:true});
    if(r.querySelector(".opt.sel")) load(paint);
  }
  window.__gcardMatch=function(){return match();}; // debug helper
  if(document.readyState==="loading") document.addEventListener("DOMContentLoaded",start); else start();
})();
