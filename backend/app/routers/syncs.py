from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.db import db
from app.services.common import now_iso, row_to_dict

router = APIRouter(tags=["校时单"])


class OpenSync(BaseModel):
    device_id: int
    source_id: int
    mode: str = Field(description="步进 或 缓变")


@router.get("/校时单")
def list_tickets():
    with db() as conn:
        return [row_to_dict(r) for r in conn.execute("SELECT * FROM sync_tickets ORDER BY id DESC").fetchall()]


@router.post("/校时单")
def open_ticket(body: OpenSync):
    if body.mode not in ("步进", "缓变"):
        raise HTTPException(400, "mode 只能是 步进 或 缓变")
    with db() as conn:
        device = conn.execute("SELECT * FROM devices WHERE id=?", (body.device_id,)).fetchone()
        source = conn.execute("SELECT * FROM sources WHERE id=?", (body.source_id,)).fetchone()
        if not device or not source:
            raise HTTPException(404, "设备或源钟不存在")
        if not source["reachable"]:
            raise HTTPException(409, "源钟不可达")
        open_n = conn.execute(
            "SELECT COUNT(*) AS c FROM sync_tickets WHERE device_id=? AND status='在途'",
            (body.device_id,),
        ).fetchone()["c"]
        if open_n:
            raise HTTPException(409, "该设备已有在途校时单")
        # 目标钟：本地钟按源钟偏移拉齐（源钟 offset 表示「本地相对源」的改正量）
        target = device["local_ms"] + source["offset_ms"]
        cur = conn.execute(
            """
            INSERT INTO sync_tickets(device_id, source_id, mode, status, target_ms, locked_offset_ms, opened_at, detail)
            VALUES (?,?,?,?,?,?,?,?)
            """,
            (
                body.device_id,
                body.source_id,
                body.mode,
                "在途",
                target,
                source["offset_ms"],
                now_iso(),
                f"开单模式={body.mode}",
            ),
        )
        tid = cur.lastrowid
        conn.execute("UPDATE devices SET sync_state=? WHERE id=?", ("校时中", body.device_id))
        conn.execute(
            "INSERT INTO align_bucket(kind, ref_id, projection, at) VALUES (?,?,?,?)",
            ("校时单", tid, f"在途/{body.mode}/目标{target}", now_iso()),
        )
        return row_to_dict(conn.execute("SELECT * FROM sync_tickets WHERE id=?", (tid,)).fetchone())


@router.post("/校时单/{ticket_id}/收口")
def close_ticket(ticket_id: int):
    with db() as conn:
        t = conn.execute("SELECT * FROM sync_tickets WHERE id=?", (ticket_id,)).fetchone()
        if not t:
            raise HTTPException(404, "校时单不存在")
        if t["status"] != "在途":
            raise HTTPException(409, "校时单不在途")
        conn.execute(
            "UPDATE sync_tickets SET status=?, closed_at=? WHERE id=?",
            ("已收口", now_iso(), ticket_id),
        )
        conn.execute("UPDATE devices SET sync_state=? WHERE id=?", ("空闲", t["device_id"]))
        return row_to_dict(conn.execute("SELECT * FROM sync_tickets WHERE id=?", (ticket_id,)).fetchone())


@router.post("/校时单/{ticket_id}/失败回滚")
def rollback_ticket(ticket_id: int):
    with db() as conn:
        t = conn.execute("SELECT * FROM sync_tickets WHERE id=?", (ticket_id,)).fetchone()
        if not t:
            raise HTTPException(404, "校时单不存在")
        if t["status"] != "在途":
            raise HTTPException(409, "仅在途单可回滚")
        conn.execute(
            "UPDATE sync_tickets SET status=?, closed_at=?, detail=? WHERE id=?",
            ("已回滚", now_iso(), (t["detail"] or "") + " | 失败回滚", ticket_id),
        )
        conn.execute("UPDATE devices SET sync_state=? WHERE id=?", ("空闲", t["device_id"]))
        return row_to_dict(conn.execute("SELECT * FROM sync_tickets WHERE id=?", (ticket_id,)).fetchone())
