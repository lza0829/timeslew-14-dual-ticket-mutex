"""脚本三：双单 target 对拍、再开收口交错旁读、两单列表旁读。

交付读侧可复核性：
* 对拍：同一夹具下现读臂与对齐旧单臂的新单 target 各自满足唯一真源，且数值可对照；
* 列表旁读：校时单列表、目标复核接口、再开审计行三处口径一致、同屏可分清；
* 收口交错旁读：旧单目标/剩余、新单目标、设备现读、绑单回执互证。
"""
from __future__ import annotations

from app.services.tickets import BASIS_ALIGN_OLD, BASIS_CURRENT


def test_双单target对拍_同夹具两臂各守真源(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 10000)
    t1 = api.open(client, did, sid, "缓变").json()
    api.slew(client, t1["id"], 800)  # 拧出明显剩余
    local_now = api.device(client, did)["local_ms"]

    # 现读臂
    tc = api.open(client, did, sid, "缓变", basis=BASIS_CURRENT).json()
    # 对齐臂（回滚现读臂后同夹具重开）
    api.rollback(client, tc["id"])
    ta = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD).json()

    # 对拍三条硬断言
    assert tc["target_basis"] == BASIS_CURRENT and ta["target_basis"] == BASIS_ALIGN_OLD
    assert tc["target_ms"] == local_now + 10000          # 现读臂真源
    assert ta["target_ms"] == t1["target_ms"]            # 对齐臂真源
    assert tc["target_ms"] != ta["target_ms"]            # 两臂可分开核


def test_目标复核接口_在途单真源同屏分清(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 7000)
    t1 = api.open(client, did, sid, "缓变").json()
    api.slew(client, t1["id"], 500)
    t2 = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD).json()

    rv = api.review(client, did)
    assert rv["当前现读local"] == api.device(client, did)["local_ms"]
    by_id = {t["id"]: t for t in rv["在途单"]}
    assert set(by_id) == {t1["id"], t2["id"]}
    # 同屏：旧单现读口径、新单对齐口径、各自 target/剩余/父单/锁存现读齐全
    assert by_id[t1["id"]]["target_basis"] == BASIS_CURRENT
    assert by_id[t2["id"]]["target_basis"] == BASIS_ALIGN_OLD
    assert by_id[t2["id"]]["parent_ticket_id"] == t1["id"]
    assert by_id[t2["id"]]["target_ms"] == t1["target_ms"]
    for t in rv["在途单"]:
        assert t["剩余ms"] == t["target_ms"] - rv["当前现读local"]
    # 再开审计行同屏可翻到，且新/旧目标都在投影字符串里
    assert rv["再开审计"], "再开必须落审计行"
    proj = rv["再开审计"][0]["projection"]
    assert str(t2["target_ms"]) in proj and str(t1["target_ms"]) in proj
    assert BASIS_ALIGN_OLD in proj


def test_校时单列表_新列回填_两单可旁读对照(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    t1 = api.open(client, did, sid, "缓变").json()
    t2 = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD).json()
    rows = {x["id"]: x for x in api.tickets(client)}
    for tid in (t1["id"], t2["id"]):
        assert rows[tid]["target_basis"] in (BASIS_CURRENT, BASIS_ALIGN_OLD)
        assert rows[tid]["locked_local_ms"] is not None
    assert rows[t1["id"]]["parent_ticket_id"] is None
    assert rows[t2["id"]]["parent_ticket_id"] == t1["id"]
    # 两单 target 旁读：对齐臂逐字相等
    assert rows[t2["id"]]["target_ms"] == rows[t1["id"]]["target_ms"]


def test_再开收口交错_列表旁读状态与绑单互证(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 9000)
    t1 = api.open(client, did, sid, "缓变").json()
    t2 = api.open(client, did, sid, "缓变", basis=BASIS_CURRENT).json()
    api.slew(client, t1["id"], 500)
    api.slew(client, t2["id"], 500)
    api.close(client, t2["id"])

    rows = {x["id"]: x for x in api.tickets(client)}
    assert rows[t1["id"]]["status"] == "在途"
    assert rows[t2["id"]]["status"] == "已收口"
    # 拧表绑单旁读：两张单都能在回执表翻到自己的行
    bound = {}
    for r in api.slew_rows(client):
        bound.setdefault(r["ticket_id"], []).append(r)
    assert t1["id"] in bound and t2["id"] in bound
    # 已收口单不再产生新回执
    before = len(bound[t2["id"]])
    rejected = api.slew(client, t2["id"], 500)
    assert rejected.status_code == 409
    after_rows = [r for r in api.slew_rows(client) if r["ticket_id"] == t2["id"]]
    assert len(after_rows) == before


def test_旧单已到站未收口_列表旁读两臂目标仍可分(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 2500)
    t1 = api.open(client, did, sid, "缓变").json()
    for _ in range(20):
        api.slew(client, t1["id"], 500)
    assert api.device(client, did)["local_ms"] == t1["target_ms"]
    # 到站未收口：对齐臂仍认这张旧单
    ta = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD).json()
    api.rollback(client, ta["id"])
    api.set_offset(client, sid, 800)
    tc = api.open(client, did, sid, "缓变", basis=BASIS_CURRENT).json()
    assert ta["target_ms"] == t1["target_ms"]
    assert tc["target_ms"] == t1["target_ms"] + 800
    rv = api.review(client, did)
    basis = {t["id"]: t["target_basis"] for t in rv["在途单"]}
    assert basis[t1["id"]] == BASIS_CURRENT and basis[tc["id"]] == BASIS_CURRENT


def test_审计行随再开次数累积_回滚不留悬空审计(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 4000)
    t1 = api.open(client, did, sid, "缓变").json()
    t2 = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD).json()
    t3 = api.open(client, did, sid, "缓变", basis=BASIS_CURRENT).json()
    rv = api.review(client, did)
    refs = {a["ref_id"] for a in rv["再开审计"]}
    assert {t2["id"], t3["id"]} <= refs  # 每次再开各一审计行
    # 回滚一张，审计行仍指向真实存在的单（不悬空），单据状态可旁读
    api.rollback(client, t3["id"])
    rv2 = api.review(client, did)
    live_ids = {t["id"] for t in rv2["全部单"]}
    assert {a["ref_id"] for a in rv2["再开审计"]} <= live_ids


def test_退役形态另立_双在途单时拒绝退役_清空后可退役(client, api, ids):
    did, sid = ids["d1"], ids["s1"]
    api.set_offset(client, sid, 3000)
    t1 = api.open(client, did, sid, "缓变").json()
    t2 = api.open(client, did, sid, "缓变", basis=BASIS_ALIGN_OLD).json()
    # 只要还有任意一张在途单，退役就被拒（退役是另一条形态，不靠灰态皮）
    r = client.post(f"/api/设备/{did}/退役")
    assert r.status_code == 409
    api.close(client, t2["id"])
    assert client.post(f"/api/设备/{did}/退役").status_code == 409  # 旧单仍在途
    api.close(client, t1["id"])
    ok = client.post(f"/api/设备/{did}/退役")
    assert ok.status_code == 200
    assert client.get(f"/api/设备/{did}").status_code == 404  # 已退役
