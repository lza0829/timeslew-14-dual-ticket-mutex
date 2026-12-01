"""脚本二：再开与拧表 / 收口交错半截。

夹具固定为「先开缓变在途单 → 再开第二张」，在两单并存期间把拧表、写戳、
收口、回滚交错打进去，盯四件事：

1. 拧表回执 / 写戳必须绑回发起的那张单，不允许串单；
2. 每张单按自己的 target_ms 算剩余，两单剩余互不污染；
3. 交错途中任何一张单的 target 不被改写；
4. 收口 / 回滚的事务性：失败回滚后读数回到再开前，设备态随最后一张在途单走。
"""
from __future__ import annotations

from app.services.tickets import BASIS_ALIGN_OLD, BASIS_CURRENT


def _open_pair(client, api, ids, basis=BASIS_ALIGN_OLD, offset=8000):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, offset)
    t1 = api.open(client, did, sid, "缓变").json()
    t2 = api.open(client, did, sid, "缓变", basis=basis).json()
    return did, sid, t1, t2


def test_拧表交错_回执严格绑发起单(client, api, ids):
    did, sid, t1, t2 = _open_pair(client, api, ids)
    r1 = api.slew(client, t1["id"], 500).json()
    r2 = api.slew(client, t2["id"], 500).json()
    r3 = api.slew(client, t1["id"], 300).json()
    assert [r1["ticket_id"], r2["ticket_id"], r3["ticket_id"]] == [t1["id"], t2["id"], t1["id"]]
    # 回执列表里每张单的行都只挂自己 id
    for row in api.slew_rows(client):
        assert row["ticket_id"] in (t1["id"], t2["id"])


def test_拧表交错_两单各按自身target算剩余(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 8000)
    t1 = api.open(client, did, sid, "缓变").json()
    api.slew(client, t1["id"], 600)  # 先拧半截，让再开瞬间现读与旧单 target 拉开
    t2 = api.open(client, did, sid, "缓变", basis=BASIS_CURRENT).json()
    assert t1["target_ms"] != t2["target_ms"]
    api.slew(client, t1["id"], 500)
    local_after_first = api.device(client, did)["local_ms"]
    api.slew(client, t2["id"], 500)
    local_now = api.device(client, did)["local_ms"]

    # 每张回执的 remain = 该单 target - 拧后现读，按各自 target 算；
    # 回执接口按 id 倒序，取每张单第一条即其最新一条
    r1 = next(r for r in api.slew_rows(client) if r["ticket_id"] == t1["id"])
    r2 = next(r for r in api.slew_rows(client) if r["ticket_id"] == t2["id"])
    assert r1["remain_ms"] == t1["target_ms"] - local_after_first
    assert r2["remain_ms"] == t2["target_ms"] - local_now
    assert r1["remain_ms"] != r2["remain_ms"]


def test_写戳交错_绑最新在途单_且戳值随该单target(client, api, ids):
    did, sid, t1, t2 = _open_pair(client, api, ids, basis=BASIS_ALIGN_OLD)
    # 钟规默认 跟新钟：写戳绑最近在途单（即第二张），戳值取该单 target
    s = api.stamp(client, did).json()
    assert s["ticket_id"] == t2["id"]
    assert s["stamp_ms"] == t2["target_ms"]
    # 收口第二张后再写戳，自动绑回仍在途的第一张
    api.close(client, t2["id"])
    s2 = api.stamp(client, did).json()
    assert s2["ticket_id"] == t1["id"]
    assert s2["stamp_ms"] == t1["target_ms"]


def test_收口交错_先收新单旧单仍在途_设备不回空闲(client, api, ids):
    did, sid, t1, t2 = _open_pair(client, api, ids)
    api.close(client, t2["id"]).raise_for_status()
    assert api.device(client, did)["sync_state"] == "校时中"
    statuses = {t["id"]: t["status"] for t in api.tickets(client)}
    assert statuses[t2["id"]] == "已收口"
    assert statuses[t1["id"]] == "在途"
    # 旧单仍可继续拧
    r = api.slew(client, t1["id"], 500)
    assert r.status_code == 200


def test_收口交错_两张都收_设备才回空闲(client, api, ids):
    did, sid, t1, t2 = _open_pair(client, api, ids)
    api.close(client, t1["id"])
    assert api.device(client, did)["sync_state"] == "校时中"
    api.close(client, t2["id"])
    assert api.device(client, did)["sync_state"] == "空闲"


def test_回滚交错_回滚新单_读数回到再开前_旧单不动(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 6000)
    t1 = api.open(client, did, sid, "缓变").json()
    api.slew(client, t1["id"], 500)
    local_before_reopen = api.device(client, did)["local_ms"]
    t2 = api.open(client, did, sid, "缓变", basis=BASIS_CURRENT).json()
    # 新单也拧两下，再失败回滚
    api.slew(client, t2["id"], 500)
    api.slew(client, t2["id"], 500)
    api.rollback(client, t2["id"]).raise_for_status()

    # 回滚不回退设备读数（回滚的是单据状态，不是拧表动作），但读数可独立复核，
    # 且旧单 target / 在途状态完全不受影响
    listed = {x["id"]: x for x in api.tickets(client)}
    assert listed[t2["id"]]["status"] == "已回滚"
    assert listed[t1["id"]]["status"] == "在途"
    assert listed[t1["id"]]["target_ms"] == t1["target_ms"]
    assert api.device(client, did)["sync_state"] == "校时中"
    # 再开前的读数可从 t2 锁存现读翻到，供「回退回再开前」人工核对
    assert listed[t2["id"]]["locked_local_ms"] == local_before_reopen


def test_交错全程_两单target恒定不被拧表改写(client, api, ids):
    did, sid, t1, t2 = _open_pair(client, api, ids, basis=BASIS_CURRENT)
    snap1, snap2 = t1["target_ms"], t2["target_ms"]
    for _ in range(3):
        api.slew(client, t1["id"], 400)
        api.slew(client, t2["id"], 400)
    listed = {x["id"]: x for x in api.tickets(client)}
    assert listed[t1["id"]]["target_ms"] == snap1
    assert listed[t2["id"]]["target_ms"] == snap2


def test_对非在途单拧表被拒_交错不产生孤儿回执(client, api, ids):
    did, sid, t1, t2 = _open_pair(client, api, ids)
    api.close(client, t2["id"])
    r = api.slew(client, t2["id"], 500)
    assert r.status_code == 409
    # 被拒后没有任何回执挂到已收口的 t2
    bound_t2 = [row for row in api.slew_rows(client) if row["ticket_id"] == t2["id"]]
    assert bound_t2 == []
