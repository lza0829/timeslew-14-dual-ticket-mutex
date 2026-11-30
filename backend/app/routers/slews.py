from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import now_iso, row_to_dict

router = APIRouter(tags=["拧表轨"])


class SlewTick(BaseModel):
    apply_ms: int = 500


@router.get("/拧表")
def list_slews():
    with db() as conn:
        return [row_to_dict(r) for r in conn.execute("SELECT * FROM slew_runs ORDER BY id DESC").fetchall()]


@router.post("/拧表/{ticket_id}")
def run_slew(ticket_id: int, body: SlewTick):
    with db() as conn:
        t = conn.execute("SELECT * FROM sync_tickets WHERE id=?", (ticket_id,)).fetchone()
        if not t:
            raise HTTPException(404, "校时单不存在")
        if t["status"] != "在途":
            raise HTTPException(409, "校时单不在途")
        if t["mode"] != "缓变":
            raise HTTPException(409, "本单不是缓变模式")
        rules = conn.execute("SELECT * FROM clock_rules WHERE id=1").fetchone()
        d = conn.execute("SELECT * FROM devices WHERE id=?", (t["device_id"],)).fetchone()
        remain = t["target_ms"] - d["local_ms"]
        delta = body.apply_ms if remain >= 0 else -body.apply_ms
        if abs(delta) > abs(remain):
            delta = remain
        new_local = d["local_ms"] + delta
        new_remain = t["target_ms"] - new_local
        conn.execute("UPDATE devices SET local_ms=? WHERE id=?", (new_local, d["id"]))
        cur = conn.execute(
            "INSERT INTO slew_runs(ticket_id, rate_ppm, remain_ms, at, result) VALUES (?,?,?,?,?)",
            (ticket_id, rules["slew_rate_ppm"], new_remain, now_iso(), "拧表推进"),
        )
        return row_to_dict(conn.execute("SELECT * FROM slew_runs WHERE id=?", (cur.lastrowid,)).fetchone())
