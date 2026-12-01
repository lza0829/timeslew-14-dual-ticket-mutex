from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.db import db
from app.services.common import now_iso, row_to_dict
from app.services.tickets import (
    BASIS_ALIGN_OLD,
    BASIS_CURRENT,
    BASIS_VALUES,
    has_other_open_ticket,
    open_ticket_tx,
)

router = APIRouter(tags=["校时单"])


class OpenSync(BaseModel):
    device_id: int
    source_id: int
    mode: str = Field(description="步进 或 缓变")
    target_basis: str | None = Field(
        default=None,
        description="再开第二张时必传：现读（锁开单瞬间设备现读）或 对齐旧单（续用旧单未完成 target）",
    )


@router.get("/校时单")
def list_tickets():
    with db() as conn:
        return [row_to_dict(r) for r in conn.execute("SELECT * FROM sync_tickets ORDER BY id DESC").fetchall()]


@router.get("/校时单/目标复核/{device_id}")
def target_truth_review(device_id: int):
    """读侧复核：同一设备的在途单 target 真源必须同屏分得清。

    把设备现读、每张在途单的 target/口径/父单/锁存现读、以及最近再开审计行
    摊在同一响应里，供「新单目标听现读还是听旧单未完成目标」人工/脚本复核。
    """
    with db() as conn:
        device = conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
        if not device:
            raise HTTPException(404, "设备不存在")
        tickets = [
            row_to_dict(r)
            for r in conn.execute(
                "SELECT * FROM sync_tickets WHERE device_id=? ORDER BY id DESC",
                (device_id,),
            ).fetchall()
        ]
        open_tickets = [t for t in tickets if t["status"] == "在途"]
        audits = [
            row_to_dict(r)
            for r in conn.execute(
                "SELECT * FROM align_bucket WHERE kind='再开审计' AND ref_id IN "
                "(SELECT id FROM sync_tickets WHERE device_id=?) ORDER BY id DESC LIMIT 10",
                (device_id,),
            ).fetchall()
        ]
        for t in open_tickets:
            t["剩余ms"] = t["target_ms"] - device["local_ms"]
        return {
            "设备": row_to_dict(device),
            "当前现读local": device["local_ms"],
            "在途单": open_tickets,
            "全部单": tickets,
            "再开审计": audits,
            "口径枚举": list(BASIS_VALUES),
        }


@router.post("/校时单")
def open_ticket(body: OpenSync):
    if body.mode not in ("步进", "缓变"):
        raise HTTPException(400, "mode 只能是 步进 或 缓变")
    if body.target_basis is not None and body.target_basis not in BASIS_VALUES:
        raise HTTPException(400, "target_basis 只能是 现读 或 对齐旧单")
    # 单事务：设备/源校验、真源解析、写单、改设备态、审计行要么全成要么全退
    with db() as conn:
        return open_ticket_tx(conn, body.device_id, body.source_id, body.mode, body.target_basis)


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
        # 双在途单时收掉一张，设备仍被另一张占着，不能回空闲
        if not has_other_open_ticket(conn, t["device_id"], ticket_id):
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
        if not has_other_open_ticket(conn, t["device_id"], ticket_id):
            conn.execute("UPDATE devices SET sync_state=? WHERE id=?", ("空闲", t["device_id"]))
        return row_to_dict(conn.execute("SELECT * FROM sync_tickets WHERE id=?", (ticket_id,)).fetchone())
