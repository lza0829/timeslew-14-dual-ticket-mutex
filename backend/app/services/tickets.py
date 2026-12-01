"""校时单开单目标真源服务。

业务硬钉：同一设备存在缓变在途单时再开第二张，新单 target 在开成瞬间只能有
一个算法真源，真源混用即错账。两条互斥口径在此收敛到唯一入口
:func:`resolve_new_target`：

* ``BASIS_CURRENT``（现读口径）：target 由开单瞬间设备现读 local 与源钟偏移算出；
* ``BASIS_ALIGN_OLD``（对齐旧单口径）：target 强制等于同设备最近一张在途单
  尚未完成的 target（同目标续拧），与设备现读无关。
"""
from __future__ import annotations

from fastapi import HTTPException

from app.services.common import now_iso, row_to_dict

# 口径常量：只用这两个字符串，不允许第三态，也不允许开单时缺省混过去
BASIS_CURRENT = "现读"
BASIS_ALIGN_OLD = "对齐旧单"
BASIS_VALUES = (BASIS_CURRENT, BASIS_ALIGN_OLD)


def resolve_new_target(conn, device: dict, source: dict, target_basis: str | None,
                       open_tickets: list[dict]) -> dict:
    """在开单事务内计算新单 target 真源。

    返回 dict：target_ms / target_basis / parent_ticket_id / locked_local_ms /
    locked_offset_ms / 旧单（若有）。任一前置不满足直接抛 HTTPException，
    调用方在外层事务里接住后整体回滚，不会留下半截脏目标。
    """
    if not open_tickets:
        # 首张开单：无旧单可对齐，永远走现读真源
        basis = BASIS_CURRENT
        parent_id = None
        target = device["local_ms"] + source["offset_ms"]
    else:
        if not target_basis:
            raise HTTPException(
                400,
                "该设备已有在途校时单：再开第二张必须显式声明 target 口径"
                "（现读=锁开单瞬间设备现读；对齐旧单=续用旧单未完成 target）",
            )
        if target_basis not in BASIS_VALUES:
            raise HTTPException(400, "target_basis 只能是 现读 或 对齐旧单")
        # 同设备在途单按 id 倒序，最近一张即「再开」动作正对的旧单
        old = open_tickets[0]
        if target_basis == BASIS_ALIGN_OLD:
            basis = BASIS_ALIGN_OLD
            parent_id = old["id"]
            # 真源唯一：旧单未完成 target 逐字继承，不掺 local、不掺 source.offset
            target = old["target_ms"]
        else:
            basis = BASIS_CURRENT
            parent_id = None
            target = device["local_ms"] + source["offset_ms"]
    return {
        "target_ms": target,
        "target_basis": basis,
        "parent_ticket_id": parent_id,
        "locked_local_ms": device["local_ms"],
        "locked_offset_ms": source["offset_ms"],
    }


def open_ticket_tx(conn, device_id: int, source_id: int, mode: str,
                   target_basis: str | None) -> dict:
    """开单全流程，必须运行在单个事务（with db()）内，失败即整体回滚。"""
    device = conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
    source = conn.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone()
    if not device or not source:
        raise HTTPException(404, "设备或源钟不存在")
    if not source["reachable"]:
        raise HTTPException(409, "源钟不可达")
    open_tickets = [
        row_to_dict(r)
        for r in conn.execute(
            "SELECT * FROM sync_tickets WHERE device_id=? AND status='在途' ORDER BY id DESC",
            (device_id,),
        ).fetchall()
    ]
    truth = resolve_new_target(conn, row_to_dict(device), row_to_dict(source),
                               target_basis, open_tickets)
    target = truth["target_ms"]
    detail = (
        f"开单模式={mode}；目标口径={truth['target_basis']}；"
        f"锁local={truth['locked_local_ms']}；锁源偏移={truth['locked_offset_ms']}"
    )
    if truth["parent_ticket_id"] is not None:
        detail += f"；续拧旧单=#{truth['parent_ticket_id']}"
    cur = conn.execute(
        """
        INSERT INTO sync_tickets(device_id, source_id, mode, status, target_ms,
                                 locked_offset_ms, opened_at, detail,
                                 target_basis, parent_ticket_id, locked_local_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            device_id,
            source_id,
            mode,
            "在途",
            target,
            truth["locked_offset_ms"],
            now_iso(),
            detail,
            truth["target_basis"],
            truth["parent_ticket_id"],
            truth["locked_local_ms"],
        ),
    )
    tid = cur.lastrowid
    conn.execute("UPDATE devices SET sync_state=? WHERE id=?", ("校时中", device_id))
    # 再开审计行：新单 target 真源同屏可分，翻 align_bucket 即可复核
    if open_tickets:
        old = open_tickets[0]
        projection = (
            f"再开#{tid}/{mode}/口径={truth['target_basis']}/"
            f"新单目标={target}/旧单#{old['id']}目标={old['target_ms']}/"
            f"开单现读={truth['locked_local_ms']}"
        )
        kind = "再开审计"
    else:
        projection = f"在途/{mode}/目标{target}/口径=现读"
        kind = "校时单"
    conn.execute(
        "INSERT INTO align_bucket(kind, ref_id, projection, at) VALUES (?,?,?,?)",
        (kind, tid, projection, now_iso()),
    )
    return row_to_dict(conn.execute("SELECT * FROM sync_tickets WHERE id=?", (tid,)).fetchone())


def has_other_open_ticket(conn, device_id: int, ticket_id: int) -> bool:
    """收口/回滚一张单后，同设备是否还有别的在途单（决定设备能否回空闲）。"""
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM sync_tickets WHERE device_id=? AND status='在途' AND id<>?",
        (device_id, ticket_id),
    ).fetchone()
    return row["c"] > 0
