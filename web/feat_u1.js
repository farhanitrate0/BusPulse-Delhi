/* U1: "Checked on real buses" badge on every trip result card.
   Self-contained: watches #results and adds a badge to each .opt card. Numbers come from
   /feat_u1/stats (web/feat_u1_stats.json + share/benchmark_294_trip_days_real.csv). */
(function(){
  var l=document.createElement("link");l.rel="stylesheet";l.href="/feat_u1.css?v=1211p1";document.head.appendChild(l);
  var S=null, cacheKey=null, cacheRoute=null, openIdx=null;
  function e(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c];});}
  function names(){
    var f=document.getElementById("from"), t=document.getElementById("to");
    var s=window.sel||{};
    return {from:(s.from||(f&&f.value)||"").trim(), to:(s.to||(t&&t.value)||"").trim()};
  }
  function load(cb){
    var n=names(), k=n.from+"|"+n.to;
    if(S&&k===cacheKey) return cb();
    fetch("/feat_u1/stats?"+new URLSearchParams({from:n.from,to:n.to})).then(function(r){return r.json();})
      .then(function(j){S=j.stats||{};cacheRoute=j.route||null;cacheKey=k;cb();}).catch(function(){});
  }
  function badgeText(){
    if(cacheRoute){
      var tr=cacheRoute.trips, ok=tr.filter(function(x){return x.ours_err!=null;});
      var avg=ok.reduce(function(a,x){return a+x.ours_err;},0)/Math.max(1,ok.length);
      var g=tr.filter(function(x){return x.google_err!=null;});
      var gavg=g.length?" vs Google "+(g.reduce(function(a,x){return a+x.google_err;},0)/g.length).toFixed(1)+" %":"";
      return "Timed on real buses · this trip "+avg.toFixed(1)+"% off"+(g.length?" (Google "+(g.reduce(function(a,x){return a+x.google_err;},0)/g.length).toFixed(1)+"%)":"");
    }
    return "Checked on real buses · error "+S.ours_mape+"% (Google "+S.google_mape+"%)";
  }
  function popHTML(){
    var h='<button class="u1-x" aria-label="Close">&times;</button><h4>How we checked this</h4>';
    if(cacheRoute){
      h+='<div>This exact trip was timed on real buses:</div><table><tr><td>Day</td><td class="n">Real</td><td class="n">Ours</td><td class="n">Google</td></tr>';
      cacheRoute.trips.forEach(function(x){
        h+='<tr><td>'+e(x.day.slice(5))+' '+e(x.time)+(x.kind==="ride"?' (ride)':'')+'</td><td class="n">'+Math.round(x.real)+' min</td><td class="n">'+
          Math.round(x.ours)+' min'+(x.ours_err!=null?' <span style="font-weight:400">('+x.ours_err+' %)</span>':'')+'</td><td class="n">'+
          (x.google!=null?Math.round(x.google)+' min':'-')+'</td></tr>';});
      h+='</table><div style="margin-top:6px"><b>Across all '+S.n_trips+' real trips:</b></div>';
    }
    h+='<table><tr><td>Our average error</td><td class="n">'+S.ours_mape+' %</td></tr>'+
       '<tr><td>Our median error</td><td class="n">'+S.ours_median+' %</td></tr>'+
       '<tr><td>Trips within 20 %</td><td class="n">'+S.within20_pct+' %</td></tr>'+
       '<tr><td>Google Maps error</td><td class="n">'+S.google_mape+' %</td></tr>'+
       '<tr><td>Bus timetable error</td><td class="n">'+S.timetable_mape+' %</td></tr></table>'+
       '<div class="u1-note">'+e(S.note)+' Real trips: '+S.n_trips+' door to door journeys on '+e(S.days)+'.</div>';
    return h;
  }
  function paint(){
    if(!S) return;
    document.querySelectorAll("#results .opt").forEach(function(card){
      if(card.querySelector(".u1-wrap")) return;
      var host=card.querySelector(".opt-h")||card, i=card.dataset.i;
      var w=document.createElement("div");w.className="u1-wrap";
      w.innerHTML='<button type="button" class="u1-badge" aria-haspopup="dialog"><span class="u1-tick">&#10003;</span><span>'+badgeText()+'</span></button>';
      w.addEventListener("click",function(ev){ev.stopPropagation();});
      w.addEventListener("keydown",function(ev){ev.stopPropagation();});
      w.querySelector(".u1-badge").addEventListener("click",function(){toggle(w,i);});
      host.appendChild(w);
      if(openIdx===i) toggle(w,i,true);
    });
  }
  function toggle(w,i,force){
    var p=w.querySelector(".u1-pop");
    document.querySelectorAll(".u1-pop").forEach(function(x){if(x!==p)x.remove();});
    if(p&&!force){p.remove();openIdx=null;return;}
    if(p) return;
    p=document.createElement("div");p.className="u1-pop";p.setAttribute("role","dialog");p.innerHTML=popHTML();
    p.querySelector(".u1-x").addEventListener("click",function(){p.remove();openIdx=null;});
    w.appendChild(p);openIdx=i;
  }
  document.addEventListener("click",function(ev){if(!ev.target.closest||!ev.target.closest(".u1-wrap")){document.querySelectorAll(".u1-pop").forEach(function(x){x.remove();});openIdx=null;}});
  function start(){
    var r=document.getElementById("results"); if(!r) return;
    new MutationObserver(function(){if(r.querySelector(".opt")) load(paint);}).observe(r,{childList:true});
    if(r.querySelector(".opt")) load(paint);
  }
  if(document.readyState==="loading") document.addEventListener("DOMContentLoaded",start); else start();
  // demo/screenshot helper: ?u1pop=1 scrolls to the first badge and opens it, ?u1pop=0 only scrolls
  var m=/[?&]u1pop=([01])/.exec(location.search);
  if(m) setTimeout(function(){var b=document.querySelector(".u1-badge");if(b){b.scrollIntoView({block:"center"});if(m[1]==="1")b.click();}},4000);
})();
