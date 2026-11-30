from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.db import db
from app.services.common import row_to_dict

router = APIRouter(tags=["设备钟册"])


class DevicePatch(BaseModel):
    local_ms: int | None = None
    drift_ppm: int | None = None
    note: str | None = None


@router.get("/设备")
def list_devices():
    with db() as conn:
        rows = conn.execute("SELECT * FROM devices ORDER BY id").fetchall()
        return [row_to_dict(r) for r in rows]


@router.get("/设备/{device_id}")
def get_device(device_id: int):
    with db() as conn:
        row = conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
        if not row:
            raise HTTPException(404, "设备不存在")
        return row_to_dict(row)


@router.patch("/设备/{device_id}")
def patch_device(device_id: int, body: DevicePatch):
    with db() as conn:
        row = conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
        if not row:
            raise HTTPException(404, "设备不存在")
        local_ms = body.local_ms if body.local_ms is not None else row["local_ms"]
        drift_ppm = body.drift_ppm if body.drift_ppm is not None else row["drift_ppm"]
        note = body.note if body.note is not None else row["note"]
        conn.execute(
            "UPDATE devices SET local_ms=?, drift_ppm=?, note=? WHERE id=?",
            (local_ms, drift_ppm, note, device_id),
        )
        return row_to_dict(conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone())


@router.post("/设备/{device_id}/退役")
def retire_device(device_id: int):
    with db() as conn:
        row = conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
        if not row:
            raise HTTPException(404, "设备不存在")
        open_n = conn.execute(
            "SELECT COUNT(*) AS c FROM sync_tickets WHERE device_id=? AND status='在途'",
            (device_id,),
        ).fetchone()["c"]
        if open_n:
            raise HTTPException(409, "有在途校时单，拒绝退役")
        conn.execute("DELETE FROM devices WHERE id=?", (device_id,))
        return {"结果": "已退役", "设备": row["name"]}
