"""脚本一：缓变在途再开第二张 —— 新单目标口径分叉断言。

业务硬钉：第二张开成瞬间新单 target 只能有一个算法真源，真源混用即错账。
本文件对同一「缓变在途再开第二张」夹具分别压两条臂：

* 现读臂：新单 target = 开单瞬间 device.local_ms + source.offset_ms，与旧单 target 可分开验；
* 对齐旧单臂：新单 target = 旧单未完成 target_ms，逐字相等。

并覆盖两侧都要验的七种交错/回滚/误伤场景。
"""
from __future__ import annotations

from app.db import db
from app.services.tickets import BASIS_ALIGN_OLD, BASIS_CURRENT


# ---------------------------------------------------------------- 分叉硬钉

def test_首单无旧单默认现读真源(client, api, ids):
    d = api.device(client, ids["d1"])
    api.set_offset(client, ids["s1"], 120)
    r = api.open(client, ids["d1"], ids["s1"], "缓变")
    assert r.status_code == 200
    t = r.json()
    assert t["target_basis"] == BASIS_CURRENT
    assert t["parent_ticket_id"] is None
    # 首单 target 由现读 + 源偏移算出
    assert t["target_ms"] == d["local_ms"] + 120
    assert t["locked_local_ms"] == d["local_ms"]


def test_再开未声明口径直接400_杜绝真源混用(client, api, ids):
    api.open(client, ids["d1"], ids["s1"], "缓变").raise_for_status()
    r = api.open(client, ids["d1"], ids["s1"], "缓变")  # 不带 target_basis
    assert r.status_code == 400
    assert "口径" in r.json()["detail"]


def test_再开非法口径400(client, api, ids):
    api.open(client, ids["d1"], ids["s1"], "缓变").raise_for_status()
    r = client.post("/api/校时单", json={
        "device_id": ids["d1"], "source_id": ids["s1"],
        "mode": "缓变", "target_basis": "随便编一个",
    })
    assert r.status_code == 400


# ------------------------------------------------ 现读臂：target 与旧单可分开验

def test_现读臂_target锁开单瞬间现读加源偏移_且与旧单分开(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 4000)
    t1 = api.open(client, did, sid, "缓变").json()
    # 旧单拧半截，制造剩余未清与新的现读
    api.slew(client, t1["id"], 500).raise_for_status()
    api.set_offset(client, sid, 250)  # 源偏移在再开前变化
    local_now = api.device(client, did)["local_ms"]
    assert local_now != t1["target_ms"]  # 旧单剩余未清

    r = api.open(client, did, sid, "缓变", basis=BASIS_CURRENT)
    assert r.status_code == 200
    t2 = r.json()
    # 现读臂真源：开单瞬间 local + 当前源偏移，不看旧单 target
    assert t2["target_ms"] == local_now + 250
    assert t2["locked_local_ms"] == local_now
    assert t2["target_basis"] == BASIS_CURRENT
    assert t2["parent_ticket_id"] is None
    # 与旧单 target 能分开验：两值不同且各自可独立读出
    assert t2["target_ms"] != t1["target_ms"]
    listed = {x["id"]: x for x in api.tickets(client)}
    assert listed[t1["id"]]["target_ms"] == t1["target_ms"]
    assert listed[t2["id"]]["target_ms"] == local_now + 250


# ------------------------------------------------ 对齐旧单臂：target 逐字相等

def test_对齐旧单臂_target等于旧单未完成目标_同目标续拧(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 4000)  # 制造非零剩余，旧单 target 高于开单现读
    t1 = api.open(client, did, sid, "缓变").json()
    api.slew(client, t1["id"], 500).raise_for_status()  # 旧单剩余未清
    local_now = api.device(client, did)["local_ms"]
    assert t1["target_ms"] - local_now > 0  # 确认旧单确实还有剩余

    r = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD)
    assert r.status_code == 200
    t2 = r.json()
    assert t2["target_ms"] == t1["target_ms"]  # 逐字继承旧单未完成 target
    assert t2["parent_ticket_id"] == t1["id"]
    assert t2["target_basis"] == BASIS_ALIGN_OLD
    # 现读也锁存留痕，但不参与 target：两口径在该夹具下结果不同
    assert t2["locked_local_ms"] == local_now
    assert t2["target_ms"] != local_now


# ------------------------------------------------ 两侧目标值相反可核

def test_两侧目标值相反可核(client, api, ids):
    """把源偏移拨到使「现读臂」目标落在旧单目标的反方向，两臂结果符号可核。"""
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 6000)
    t1 = api.open(client, did, sid, "缓变").json()
    api.slew(client, t1["id"], 500)
    local_now = api.device(client, did)["local_ms"]
    # 让 local+offset 明显大于旧单 target：现读臂目标在上，对齐臂目标在下，方向相反
    big_offset = t1["target_ms"] - local_now + 3000
    api.set_offset(client, sid, big_offset)

    t_cur = api.open(client, did, sid, "缓变", basis=BASIS_CURRENT).json()
    api.rollback(client, t_cur["id"]).raise_for_status()  # 清掉再开，换臂重开
    t_align = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD).json()

    assert t_cur["target_ms"] == local_now + big_offset
    assert t_align["target_ms"] == t1["target_ms"]
    # 两臂目标分居旧单/现读两侧，方向相反且数值可核
    assert (t_cur["target_ms"] - t1["target_ms"]) > 0
    assert (t_align["target_ms"] - t_cur["target_ms"]) < 0
    assert t_align["target_ms"] != t_cur["target_ms"]


# ================================================= 两侧都验的七种场景

def test_场景1_旧单剩余未清再开_两臂各自成立(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 3000)
    t1 = api.open(client, did, sid, "缓变").json()
    api.slew(client, t1["id"], 200)
    local_now = api.device(client, did)["local_ms"]
    old_remain = t1["target_ms"] - local_now
    assert old_remain != 0

    tc = api.open(client, did, sid, "缓变", basis=BASIS_CURRENT).json()
    assert tc["target_ms"] == local_now + 3000
    api.rollback(client, tc["id"])
    ta = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD).json()
    assert ta["target_ms"] == t1["target_ms"]


def test_场景2_旧单已到站未收口再开_两臂目标仍分得清(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 3000)
    t1 = api.open(client, did, sid, "缓变").json()
    # 一路拧到到站（剩余归零）但不收口
    for _ in range(20):
        api.slew(client, t1["id"], 500)
    local_at_target = api.device(client, did)["local_ms"]
    assert local_at_target == t1["target_ms"]  # 已到站

    # 现读臂：此时现读==旧目标，给源一个非零偏移把两臂拉开
    api.set_offset(client, sid, 700)
    tc = api.open(client, did, sid, "缓变", basis=BASIS_CURRENT).json()
    assert tc["target_ms"] == local_at_target + 700
    api.rollback(client, tc["id"])
    ta = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD).json()
    assert ta["target_ms"] == t1["target_ms"]  # 旧单虽到站未收口，仍是未完成 target
    assert ta["target_ms"] != tc["target_ms"]


def test_场景3_再开与拧表交错半截_绑单不串(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 5000)
    t1 = api.open(client, did, sid, "缓变").json()
    api.slew(client, t1["id"], 500)
    t2 = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD).json()
    # 交错：旧单再拧、新单再拧，回执必须各绑各单
    r1 = api.slew(client, t1["id"], 500).json()
    r2 = api.slew(client, t2["id"], 500).json()
    assert r1["ticket_id"] == t1["id"]
    assert r2["ticket_id"] == t2["id"]
    bound = {row["ticket_id"] for row in api.slew_rows(client)}
    assert {t1["id"], t2["id"]} <= bound
    # 两单 target 自始至终没被拧表改写
    listed = {x["id"]: x for x in api.tickets(client)}
    assert listed[t1["id"]]["target_ms"] == t1["target_ms"]
    assert listed[t2["id"]]["target_ms"] == t2["target_ms"]


def test_场景4_再开与收口交错_收口一张不误伤另一张(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    t1 = api.open(client, did, sid, "缓变").json()
    t2 = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD).json()
    # 先收口新单，旧单仍在途；设备不应回空闲
    api.close(client, t2["id"]).raise_for_status()
    assert api.device(client, did)["sync_state"] == "校时中"
    listed = {x["id"]: x for x in api.tickets(client)}
    assert listed[t2["id"]]["status"] == "已收口"
    assert listed[t1["id"]]["status"] == "在途"
    assert listed[t1["id"]]["target_ms"] == t1["target_ms"]  # 旧单 target 未被动
    # 再收口旧单，设备才回空闲
    api.close(client, t1["id"]).raise_for_status()
    assert api.device(client, did)["sync_state"] == "空闲"


def test_场景5_半截脏目标回滚_读数回到再开前(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    t1 = api.open(client, did, sid, "缓变").json()
    local_before = api.device(client, did)["local_ms"]

    # 开第二张（现读臂），随后失败回滚：设备读数必须回到再开前，脏单不在途
    t2 = api.open(client, did, sid, "缓变", basis=BASIS_CURRENT).json()
    assert t2["target_ms"] == local_before
    api.rollback(client, t2["id"]).raise_for_status()
    assert api.device(client, did)["local_ms"] == local_before  # 读数回到再开前
    listed = {x["id"]: x for x in api.tickets(client)}
    assert listed[t2["id"]]["status"] == "已回滚"
    assert listed[t2["id"]]["target_ms"] == t2["target_ms"]    # 目标留痕可翻，但已不在途
    assert listed[t1["id"]]["status"] == "在途"                 # 旧单不受影响
    assert not any(x["id"] == t2["id"] and x["status"] == "在途" for x in api.tickets(client))


def test_场景5b_事务内层抛错整体回滚_无脏单无脏审计(client, api, ids):
    """模拟 INSERT 之后、COMMIT 之前抛异常：with db() 必须整体回滚。"""
    did, sid = ids["d1"], ids["s1"]
    api.open(client, did, sid, "缓变").json()
    before = api.tickets(client)
    import app.services.tickets as svc

    class _Boom(Exception):
        pass

    try:
        with db() as conn:
            svc.open_ticket_tx(conn, did, sid, "缓变", BASIS_CURRENT)
            raise _Boom("模拟目标写入一半失败")
    except _Boom:
        pass
    # 回滚后：没有新增单、没有半截审计行（审计与单同事务，同生共死）
    after = api.tickets(client)
    assert len(after) == len(before)
    assert api.device(client, did)["sync_state"] == "校时中"  # 旧单仍占着
    rv = api.review(client, did)
    audit_refs = {a["ref_id"] for a in rv["再开审计"]}
    assert not (audit_refs - {t["id"] for t in after})  # 无悬空审计行指向不存在的单


def test_场景6_现读臂_旧单target变化不得串改新单(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    t1 = api.open(client, did, sid, "缓变").json()
    local_now = api.device(client, did)["local_ms"]
    t2 = api.open(client, did, sid, "缓变", basis=BASIS_CURRENT).json()
    new_snapshot = t2["target_ms"]
    # 旁路把旧单 target 改掉（模拟旧单口径被改/重算），新单 target 不得被串
    with db() as conn:
        conn.execute("UPDATE sync_tickets SET target_ms=? WHERE id=?",
                     (t1["target_ms"] + 9999, t1["id"]))
    listed = {x["id"]: x for x in api.tickets(client)}
    assert listed[t2["id"]]["target_ms"] == new_snapshot
    assert listed[t2["id"]]["target_ms"] == local_now  # 真源仍是开单瞬间现读


def test_场景7_对齐臂_设备现读拧花不得改写新单target(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    t1 = api.open(client, did, sid, "缓变").json()
    t2 = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD).json()
    assert t2["target_ms"] == t1["target_ms"]
    # 把设备现读拧花（大幅 PATCH 偏离），新单 target 必须纹丝不动
    api.set_local(client, did, t1["target_ms"] - 12345)
    listed = {x["id"]: x for x in api.tickets(client)}
    assert listed[t2["id"]]["target_ms"] == t1["target_ms"]
    assert listed[t2["id"]]["target_basis"] == BASIS_ALIGN_OLD
    # 复核接口同屏仍能分清两单真源
    rv = api.review(client, did)
    basis_by_id = {t["id"]: t["target_basis"] for t in rv["在途单"]}
    assert basis_by_id[t1["id"]] == BASIS_CURRENT
    assert basis_by_id[t2["id"]] == BASIS_ALIGN_OLD
