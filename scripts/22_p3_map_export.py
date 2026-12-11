"""P3 map export: zone OD matrix (bus + metro, weekday peak / off-peak) -> web/p3_od.js for web/p3.html.

Inputs (made by explore/ps3/p3_proto.py, local-only): explore/ps3/zones_hex.geojson, od_weekday_zone_mode.parquet.
Output: web/p3_od.js (window.P3 = {...}), small enough to ship and to open from disk.
Per period (peak, offpeak, all) and mode (bus, metro, both), per zone: [trips starting, trips ending, trips inside
the zone, top destinations [[zone index, trips], ...]].
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
P3 = ROOT / "explore" / "ps3"
TOP = 6

g = json.loads((P3 / "zones_hex.geojson").read_text())
zones = [f["properties"]["zone"] for f in g["features"]]
idx = {z: i for i, z in enumerate(zones)}
zl = [{"z": f["properties"]["zone"], "n": f["properties"]["label"],
       "p": [[round(x, 4), round(y, 4)] for x, y in f["geometry"]["coordinates"][0][:-1]]} for f in g["features"]]

d = pd.read_parquet(P3 / "od_weekday_zone_mode.parquet")
miss = ~(d.oz.isin(idx) & d.dz.isin(idx))
d = d[~miss]
d["o"] = d.oz.map(idx)
d["d"] = d.dz.map(idx)

out = {}
for per in ("peak", "offpeak", "all"):
    a = d if per == "all" else d[d.per == per]
    out[per] = {}
    for mode in ("bus", "metro", "both"):
        b = a if mode == "both" else a[a["mode"] == mode]
        m = b.groupby(["o", "d"]).w.sum()
        starts = m.groupby(level=0).sum()
        ends = m.groupby(level=1).sum()
        rows = []
        for i in range(len(zones)):
            inside = float(m.get((i, i), 0.0))
            top = []
            if i in starts.index:
                s = m.loc[i].drop(i, errors="ignore").nlargest(TOP)
                top = [[int(j), int(round(w))] for j, w in s.items() if w >= 1]
            rows.append([int(round(starts.get(i, 0))), int(round(ends.get(i, 0))), int(round(inside)), top])
        out[per][mode] = rows

tot = {f"{p}/{m}": round(sum(r[0] for r in out[p][m]) / 1e5, 2) for p in out for m in out[p]}
r = json.loads((P3 / "results.json").read_text())
meta = {"totals_lakh": tot, "dropped_rows_no_zone": int(miss.sum()),
        "peak_hours": "08-11 and 17-20", "metro_backtest_err_pct": r["metro_od"]["backtest_jan24_seed_to_jan25"]["abs_err_pct_after_ipf"],
        "bus_source": "Oct 2026 e-tickets scaled to bus totals", "metro_source": "DMRC Jan 2025 OD, IPF to weekday footfall"}
js = "window.P3=" + json.dumps({"zones": zl, "od": out, "meta": meta}, separators=(",", ":")) + ";\n"
(ROOT / "web" / "p3_od.js").write_text(js, encoding="utf-8")
print(json.dumps(meta, indent=1))
print("web/p3_od.js", round(len(js) / 1024), "KB")
