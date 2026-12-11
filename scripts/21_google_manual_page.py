"""Plan B (no API key): a local page for reading Google Maps bus times by hand, about 30 s per trip.

    python scripts/21_google_manual_page.py            # 150 trips -> data/google_manual.html, open it in a browser
    python scripts/21_google_manual_page.py --n 100

Flow per trip: the page opens Google Maps transit directions for the trip in a second tab; you read the
fastest BUS-ONLY time, type the minutes, press Enter. The page saves to the browser (safe to close and reopen),
records the actual weekday and time you looked it up (Google shows "leave now"), and opens the next trip.
"Download CSV" saves google_benchmark.csv in the format scripts/05_google_compare.py reads.
Trips come from data/google_big_template.csv (made by scripts/20 --make-big), else the 100-row landmark template.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402

PAGE = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Google bus times: manual entry</title>
<style>
body{font:16px system-ui,sans-serif;max-width:860px;margin:24px auto;padding:0 12px;color:#222}
.card{border:2px solid #1a73e8;border-radius:10px;padding:16px;margin:12px 0}
.od{font-size:20px;font-weight:600;margin:6px 0 12px}
input{font-size:20px;padding:6px;width:110px}#routes{width:260px;font-size:16px}
button{font-size:16px;padding:7px 12px;margin:4px 4px 0 0;cursor:pointer}
.bar{height:10px;background:#eee;border-radius:5px}.bar>div{height:10px;background:#1a73e8;border-radius:5px}
table{border-collapse:collapse;font-size:13px;width:100%}td,th{border-bottom:1px solid #ddd;padding:3px 5px;text-align:left}
.help{background:#f6f8fa;padding:10px 14px;border-radius:8px;font-size:14px}
</style></head><body>
<h2>Google Maps bus times: manual entry</h2>
<div class="help"><b>How (about 30 s per trip):</b> Press <b>Open in Google Maps</b> (or Enter on an empty box).
In Maps, keep <b>Transit</b>, and use <b>Options, then Bus</b> so only buses are used (Maps usually remembers it).
Type the minutes of the <b>top card</b> (the one leaving at the time shown; it includes the wait). Metro in it or no bus route? press <b>No route</b>. Then and press <b>Enter</b>: it saves and opens the next trip.
Optional: the bus numbers, e.g. <i>534 + 0OMS</i>. No bus-only route? Press <b>No route</b>.
Everything is saved in this browser. When done (or anytime) press <b>Download CSV</b>.</div>
<div class="card"><div id="pos"></div><div class="od" id="od"></div><div id="slot" style="color:#555"></div>
<button id="open">Open in Google Maps</button><br><br>
Minutes: <input id="min" type="text" autocomplete="off" placeholder="65 or 1 hr 5 min" autofocus> <b id="parsed"></b> &nbsp; Buses: <input id="routes" placeholder="optional">
<br><button id="save">Save + next (Enter)</button><button id="none">No route / metro (Shift+Enter)</button>
<button id="back">Back</button><button id="dl">Download CSV</button></div>
<div class="bar"><div id="prog"></div></div><p id="stat"></p>
<table><thead><tr><th>#</th><th>trip</th><th>looked up</th><th>min</th><th>buses</th></tr></thead><tbody id="done"></tbody></table>
<script>
const T = __TRIPS__, KEY = "gbench_v1___START__";
let S = JSON.parse(localStorage.getItem(KEY) || "{}"), i = 0, w = null;
const $ = id => document.getElementById(id);
const DAYS = ["sunday","monday","tuesday","wednesday","thursday","friday","saturday"];
const SLOTS=["18:50","18:55","19:00","19:05"],IST=19800000;
function nextWed(hm){const now=Date.now(),p=hm.split(":");for(let k=0;k<=7;k++){const d=new Date(now+IST+k*864e5);
 if(d.getUTCDay()===3){const ts=Date.UTC(d.getUTCFullYear(),d.getUTCMonth(),d.getUTCDate(),+p[0],+p[1]);
 if(ts-IST>now+60000)return Math.round(ts/1000);}}return null;}
function url(t,hm){const ts=nextWed(hm);return "https://www.google.com/maps/dir/"+t.olat+","+t.olon+"/"+t.dlat+","+t.dlon+"/data="+(ts?"!4m7!4m6!2m4!5e0!6e0!7e2!8j"+ts+"!3e3":"!4m4!4m3!2m1!5e0!3e3");}
function firstOpen(){for(let k=0;k<T.length;k++) if(!S[k]) return k; return T.length-1;}
function stamp(){const d=new Date(), m=Math.round(d.getMinutes()/5)*5, h=d.getHours()+(m==60?1:0);
  return {weekday:DAYS[d.getDay()], time:String(h%24).padStart(2,"0")+":"+String(m%60).padStart(2,"0"), iso:d.toISOString()};}
function openMaps(){const t=T[i], hm=SLOTS[i%4]; t._st={weekday:"wednesday",time:hm,iso:new Date().toISOString()};
  $("slot").textContent="Map should say Depart at "+hm+" next Wednesday"; w=window.open(url(t,hm),"gmaps"); $("min").focus();}
function show(){const t=T[i], n=Object.keys(S).length;
  $("pos").textContent="Trip "+(i+1)+" of "+T.length; $("od").textContent=t.o+"  →  "+t.d;
  $("min").value=S[i]&&S[i].min!=null?S[i].min:""; $("routes").value=S[i]?S[i].routes:"";
  $("prog").style.width=(100*n/T.length)+"%"; $("stat").textContent=n+" done, "+(T.length-n)+" left";
  $("done").innerHTML=Object.entries(S).sort((a,b)=>b[0]-a[0]).slice(0,12).map(([k,v])=>
    "<tr><td>"+(+k+1)+"</td><td>"+T[k].o+" → "+T[k].d+"</td><td>"+v.weekday+" "+v.time+"</td><td>"+(v.min??"none")+"</td><td>"+(v.routes||"")+"</td></tr>").join("");
  $("min").focus();}
function save(min){const t=T[i], st=t._st||stamp();
  S[i]={min:min, routes:$("routes").value.trim(), weekday:st.weekday, time:st.time, iso:st.iso};
  localStorage.setItem(KEY, JSON.stringify(S)); if(i<T.length-1){i++; show(); openMaps();} else show();}
$("open").onclick=openMaps; $("back").onclick=()=>{if(i>0){i--;show();}};
function pm(s){s=(s||"").toLowerCase().trim(); if(!s)return NaN;
  let m=s.match(/^(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hour|hours)\s*(?:(\d+)\s*(?:m|min|mins|minute|minutes)?)?$/);
  if(m)return +m[1]*60+(+m[2]||0);
  m=s.match(/^(\d+(?:\.\d+)?)\s*(?:m|min|mins|minute|minutes)?$/); return m?+m[1]:NaN;}
$("min").addEventListener("input",()=>{const v=pm($("min").value); $("parsed").textContent=v>0?"= "+v+" min":"";});
$("save").onclick=()=>{const v=pm($("min").value); if(v>0) save(v); else openMaps();};
$("none").onclick=()=>save(null);
$("min").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault(); if(e.shiftKey) save(null); else $("save").click();}});
$("routes").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();$("save").click();}});
$("dl").onclick=()=>{const q=s=>'"'+String(s).replace(/"/g,'""')+'"';
  const rows=[["origin_name","origin_lat","origin_lon","dest_name","dest_lat","dest_lon","weekday","depart_time","google_minutes","google_routes","looked_up_iso"]];
  Object.entries(S).forEach(([k,v])=>{const t=T[k]; rows.push([t.o,t.olat,t.olon,t.d,t.dlat,t.dlon,v.weekday,v.time,v.min??"",v.routes,v.iso]);});
  const a=document.createElement("a"); a.href=URL.createObjectURL(new Blob([rows.map(r=>r.map(q).join(",")).join("\n")],{type:"text/csv"}));
  a.download="google_benchmark.csv"; a.click();};
i=firstOpen(); show();
</script></body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--start", type=int, default=0, help="skip the first START trips (to split work between people)")
    ap.add_argument("--out", default=str(config.DATA / "google_manual.html"))
    a = ap.parse_args()
    src = config.DATA / "google_big_template.csv"
    if not src.exists():
        src = config.DATA / "google_benchmark_template.csv"
    if not src.exists():
        sys.exit("No trips: run  python scripts/20_google_routes_fetch.py --make-big 1500  first (no key needed).")
    rows = list(csv.DictReader(open(src, encoding="utf-8")))[a.start:a.start + a.n]
    trips = [{"o": r["origin_name"], "olat": r["origin_lat"], "olon": r["origin_lon"],
              "d": r["dest_name"], "dlat": r["dest_lat"], "dlon": r["dest_lon"]} for r in rows]
    Path(a.out).write_text(PAGE.replace("__TRIPS__", json.dumps(trips)).replace("__START__", str(a.start)), encoding="utf-8")
    print(f"{len(trips)} trips -> {a.out}\nOpen it in Chrome. Then save the downloaded google_benchmark.csv to "
          f"data/ and run: python scripts/05_google_compare.py --csv data/google_benchmark.csv --out-dir explore/google_manual")


if __name__ == "__main__":
    main()
