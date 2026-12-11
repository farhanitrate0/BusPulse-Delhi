"""U5 route reliability grades: serves the UI add-on files and the precomputed grade table.

Grades are built offline by explore/u5_build.py into web/feat_u5_grades.json.
"""
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

WEB = Path(__file__).resolve().parents[1] / "web"
router = APIRouter(include_in_schema=False)


@router.get("/feat_u5.js")
def u5_js():
    return FileResponse(WEB / "feat_u5.js", media_type="application/javascript")


@router.get("/feat_u5.css")
def u5_css():
    return FileResponse(WEB / "feat_u5.css", media_type="text/css")


@router.get("/reliability")
def u5_page():
    """Route reliability page: grade finder, how the grade is made, Delhi-wide charts, best and worst lists."""
    return FileResponse(WEB / "reliability.html")


@router.get("/feat_u5_grades.json")
def u5_grades():
    return FileResponse(WEB / "feat_u5_grades.json", media_type="application/json")


@router.get("/api/reliability/{route}")
def u5_route(route: str):
    d = json.loads((WEB / "feat_u5_grades.json").read_text(encoding="utf-8"))["routes"]
    r = d.get(route)
    if r is None:
        raise HTTPException(404, "no grade for this route")
    return {"route": route, "grade": r["g"], "score": r["s"], "reasons": r["why"]}
