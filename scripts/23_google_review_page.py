"""Verify page for hand-collected Google times: steps through each trip (opens the bus-only map), Enter confirms or
changes the minutes, Shift+Enter drops a metro/no-route trip, then download a cleaned CSV that 05_google_compare.py can read.

    python scripts/23_google_review_page.py --csv ../../google_benchmark.csv
    open data/google_review.html in Chrome

Suspect rows are pre-ticked by a simple rule (straight-line speed >= 12.5 km/h, <= 20 min, or blank). It is only
a hint: you decide. Downloads: google_benchmark_clean.csv (ticked rows removed) and google_benchmark_flags.csv (all rows
plus a metro_used column).
"""
import argparse, csv, json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config

PAGE = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Verify Google times</title>
<style>body{font:15px system-ui,sans-serif;max-width:900px;margin:16px auto;padding:0 12px;color:#222}
.card{border:2px solid #1a73e8;border-radius:10px;padding:14px;margin:10px 0}.card.sus{border-color:#e8710a;background:#fff8ef}
.card.drop{border-color:#c5221f;background:#fdeded}.od{font-size:20px;font-weight:600;margin:6px 0}
input.big{font-size:26px;width:150px;padding:6px}button{font-size:15px;padding:7px 12px;margin:4px 4px 0 0;cursor:pointer}
.bar{height:10px;background:#eee;border-radius:5px}.bar>div{height:10px;background:#1a73e8;border-radius:5px}
table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-bottom:1px solid #ddd;padding:3px 5px;text-align:left}
tr.cur{background:#e8f0fe}tr.dr{color:#999;text-decoration:line-through}.ok{color:#188038}.help{background:#f6f8fa;padding:8px 12px;border-radius:8px;font-size:13px}</style></head><body>
<h3>Verify Google times</h3>
<div class="help"><b>Flow:</b> the map opens (bus only). Look at the list, read the <b>fastest all-bus total</b> (same rule for every trip).
Same as the box? press <b>Enter</b>. Different? type the new time (<i>1 hr 5 min</i> ok) and press <b>Enter</b>.
Metro used or no bus route? press <b>Shift+Enter</b> (drops the trip). <b>Esc</b> = skip without verifying. Saved in this browser.</div>
<label><input type="checkbox" id="sonly"> suspects only (orange)</label>
<div class="card" id="card"><div id="pos"></div><div class="od" id="od"></div><div id="meta"></div>
<button id="open">Open map again</button><br><br>
Minutes: <input id="min" class="big" autocomplete="off"> <b id="parsed"></b><br>
<button id="ok">Enter: confirm / change</button><button id="dr">Shift+Enter: drop (metro)</button><button id="un">Undo drop</button>
<button id="back">Back</button><button id="skip">Skip</button></div>
<div class="bar"><div id="prog"></div></div><p id="stat"></p>
<button id="dl">Download clean CSV</button><button id="dl2">Download flags CSV</button>
<table><thead><tr><th>#</th><th>trip</th><th>min</th><th>status</th></tr></thead><tbody id="b"></tbody></table>
<script>
const R=__ROWS__, KEY="gverify_v1_"+R.length; const $=id=>document.getElementById(id);
let S=JSON.parse(localStorage.getItem(KEY)||"null")||R.map(r=>({min:r.min,drop:r.sus&&!(r.min>0),ver:false,orig:r.min}));
function pm(s){s=String(s||"").toLowerCase().trim();if(!s)return NaN;let m=s.match(/^(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hour|hours)\s*(?:(\d+)\s*(?:m|min|mins)?)?$/);
 if(m)return +m[1]*60+(+m[2]||0);m=s.match(/^(\d+(?:\.\d+)?)\s*(?:m|min|mins)?$/);return m?+m[1]:NaN;}
const DAYS=["sunday","monday","tuesday","wednesday","thursday","friday","saturday"],IST=19800000;
function target(r){const now=Date.now(),hm=String(r.t||"18:55").split(":");for(let k=0;k<=7;k++){const d=new Date(now+IST+k*864e5);
 if(DAYS[d.getUTCDay()]===String(r.wd).toLowerCase()){const ts=Date.UTC(d.getUTCFullYear(),d.getUTCMonth(),d.getUTCDate(),+hm[0],+hm[1]);
 if(ts>now+60000)return {ts:Math.round(ts/1000),label:d.toUTCString().slice(0,11)+" "+r.t+" IST"};}}return null;}
const url=r=>{const g=target(r);return "https://www.google.com/maps/dir/"+r.olat+","+r.olon+"/"+r.dlat+","+r.dlon+"/data="+(g?"!4m7!4m6!2m4!5e0!6e0!7e2!8j"+g.ts+"!3e3":"!4m4!4m3!2m1!5e0!3e3");};
let i=0,w=null;
const ok=k=>!$("sonly").checked||R[k].sus;
function next(from){for(let k=from;k<R.length;k++)if(ok(k)&&!S[k].ver)return k;for(let k=0;k<R.length;k++)if(ok(k)&&!S[k].ver)return k;return Math.min(from,R.length-1);}
function save(){localStorage.setItem(KEY,JSON.stringify(S));}
function openMap(){w=window.open(url(R[i]),"gmaps");$("min").focus();$("min").select();}
function show(){const r=R[i],s=S[i];$("pos").textContent="Row "+(i+1)+" of "+R.length+(s.ver?"  (verified)":"");
 $("od").textContent=r.o+"  →  "+r.d;$("meta").textContent="Collected "+r.wd+" "+r.t+" → map should say Depart at "+((target(r)||{}).label||"?")+". "+r.km+" km, "+r.kmh+" km/h"+(r.sus?"  — SUSPECT":"")+(s.orig!=s.min?"  — you changed it from "+s.orig:"");
 $("card").className="card"+(s.drop?" drop":r.sus?" sus":"");$("min").value=s.min??"";$("parsed").textContent="";
 const n=S.filter(x=>x.ver).length,d=S.filter(x=>x.drop).length;$("prog").style.width=(100*n/R.length)+"%";
 $("stat").textContent=n+" verified of "+R.length+", "+d+" dropped, "+(R.length-d)+" kept";
 $("b").innerHTML=R.map((r,k)=>"<tr class='"+(k==i?"cur ":"")+(S[k].drop?"dr":"")+"' data-k='"+k+"' style='cursor:pointer'><td>"+(k+1)+"</td><td>"+r.o+" → "+r.d+"</td><td>"+(S[k].min??"")+"</td><td>"+(S[k].drop?"dropped":S[k].ver?"<span class=ok>verified"+(S[k].orig!=S[k].min?" (changed)":"")+"</span>":r.sus?"suspect":"")+"</td></tr>").join("");
 const c=document.querySelector("tr.cur");if(c)c.scrollIntoView({block:"nearest"});}
function go(k,open){i=k;show();if(open)openMap();else $("min").focus();}
function confirmRow(drop){const s=S[i];if(drop){s.drop=true;s.ver=true;}else{const v=pm($("min").value);if(!(v>0)){alert("Type minutes first (or Shift+Enter to drop)");return;}s.min=v;s.drop=false;s.ver=true;}
 save();go(next(i+1),true);}
$("ok").onclick=()=>confirmRow(false);$("dr").onclick=()=>confirmRow(true);
$("un").onclick=()=>{S[i].drop=false;S[i].ver=false;save();show();};
$("back").onclick=()=>go(Math.max(0,i-1),true);$("skip").onclick=()=>go(next(i+1),true);$("open").onclick=openMap;
$("min").addEventListener("input",()=>{const v=pm($("min").value);$("parsed").textContent=v>0?"= "+v+" min":"";});
$("min").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();confirmRow(e.shiftKey);}else if(e.key==="Escape"){go(next(i+1),true);}});
$("b").addEventListener("click",e=>{const t=e.target.closest("tr");if(t)go(+t.dataset.k,true);});
$("sonly").onchange=()=>go(next(0),false);
function dl(name,rows){const q=s=>'"'+String(s??"").replace(/"/g,'""')+'"';const a=document.createElement("a");
 a.href=URL.createObjectURL(new Blob([rows.map(r=>r.map(q).join(",")).join("\n")],{type:"text/csv"}));a.download=name;a.click();}
const H=["origin_name","origin_lat","origin_lon","dest_name","dest_lat","dest_lon","weekday","depart_time","google_minutes","google_routes","looked_up_iso"];
const line=(r,k)=>[r.o,r.olat,r.olon,r.d,r.dlat,r.dlon,r.wd,r.t,S[k].min,r.routes,r.iso];
$("dl").onclick=()=>dl("google_benchmark_clean.csv",[H].concat(R.map((r,k)=>S[k].drop||!(S[k].min>0)?null:line(r,k)).filter(Boolean)));
$("dl2").onclick=()=>dl("google_benchmark_flags.csv",[H.concat("metro_used","verified","original_minutes")].concat(R.map((r,k)=>line(r,k).concat(S[k].drop?1:0,S[k].ver?1:0,S[k].orig))));
i=next(0);show();
</script></body></html>"""


def hav(a, b, c, d):
    p = math.pi / 180
    x = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", default=str(config.DATA / "google_review.html"))
    ap.add_argument("--kmh", type=float, default=12.5, help="straight-line km/h at or above which a row is suspect")
    a = ap.parse_args()
    rows = []
    for r in csv.DictReader(open(a.csv, encoding="utf-8")):
        m = float(r["google_minutes"]) if r["google_minutes"].strip() else None
        km = hav(*[float(r[c]) for c in ("origin_lat", "origin_lon", "dest_lat", "dest_lon")])
        kmh = km / m * 60 if m else 0
        rows.append({"o": r["origin_name"], "d": r["dest_name"], "olat": r["origin_lat"], "olon": r["origin_lon"],
                     "dlat": r["dest_lat"], "dlon": r["dest_lon"], "wd": r["weekday"], "t": r["depart_time"],
                     "routes": r.get("google_routes", ""), "iso": r.get("looked_up_iso", ""), "min": m,
                     "km": round(km, 1), "kmh": round(kmh, 1), "sus": m is None or kmh >= a.kmh or m <= 20})
    Path(a.out).write_text(PAGE.replace("__ROWS__", json.dumps(rows)), encoding="utf-8")
    print(f"{len(rows)} rows, {sum(r['sus'] for r in rows)} suspects -> {a.out}")


if __name__ == "__main__":
    main()
