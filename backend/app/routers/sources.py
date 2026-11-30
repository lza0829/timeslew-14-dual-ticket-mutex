from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import row_to_dict

router = APIRouter(tags=["源钟旁读"])


class SourcePatch(BaseModel):
    reachable: int | None = None
    offset_ms: int | None = None
    weight: int | None = None


@router.get("/源钟")
def list_sources():
    with db() as conn:
        return [row_to_dict(r) for r in conn.execute("SELECT * FROM sources ORDER BY id").fetchall()]


@router.patch("/源钟/{source_id}")
def patch_source(source_id: int, body: SourcePatch):
    with db() as conn:
        row = conn.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone()
        if not row:
            raise HTTPException(404, "源钟不存在")
        reachable = body.reachable if body.reachable is not None else row["reachable"]
        offset_ms = body.offset_ms if body.offset_ms is not None else row["offset_ms"]
        weight = body.weight if body.weight is not None else row["weight"]
        conn.execute(
            "UPDATE sources SET reachable=?, offset_ms=?, weight=? WHERE id=?",
            (reachable, offset_ms, weight, source_id),
        )
        return row_to_dict(conn.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone())
