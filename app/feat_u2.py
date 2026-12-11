"""U2 benchmark explorer: serves the static files of the "Test us vs Google" panel.

web/feat_u2.js, web/feat_u2.css and web/feat_u2_bench.json (built by explore/feat_u2_build.py from
share/benchmark_294_*.csv). Registered in app/api.py with one include_router line.
"""
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

WEB = Path(__file__).resolve().parents[1] / "web"
FILES = {"feat_u2.js": "application/javascript", "feat_u2.css": "text/css",
         "feat_u2_bench.json": "application/json",
         "feat_gcard.js": "application/javascript",
         "feat_mobile.css": "text/css"}  # G-card: Google vs ours on the selected trip card

router = APIRouter()


def _route(name: str, media: str):
    # explicit paths only, so no other route of the app can be shadowed
    router.add_api_route("/" + name, lambda: FileResponse(WEB / name, media_type=media),
                         methods=["GET"], include_in_schema=False)


for _n, _m in FILES.items():
    _route(_n, _m)
