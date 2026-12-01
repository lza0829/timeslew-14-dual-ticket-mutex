"""pytest 公共夹具：每用例一个全新临时库，跑完即弃。

运行方式（仓库外解释器，避免受工作目录污染）：
    TIMESLEW_DB 由本文件强制指到临时路径；
    /tmp/venv/bin/python -m pytest backend/tests -q
"""
from __future__ import annotations

import os
import pathlib
import sys

import pytest

# 无论从哪个目录起 pytest，都能 import 到 backend/app
_BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND_ROOT))

# 必须在 import app.* 之前落库路径：app.config 在导入时读这个环境变量
_TEST_DB = pathlib.Path("/tmp/timeslew_pytest.db")
os.environ["TIMESLEW_DB"] = str(_TEST_DB)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.seed import seed_if_empty  # noqa: E402


def _reset_db() -> None:
    for suffix in ("", "-wal", "-shm"):
        pathlib.Path(str(_TEST_DB) + suffix).unlink(missing_ok=True)
    # 全新库：建表 + 种子设备/源钟/钟规
    seed_if_empty()


@pytest.fixture
def client():
    _reset_db()
    with TestClient(app) as c:
        yield c


# ---- 业务动作薄封装：测试脚本只表达「开单/拧表/收口/回滚/旁读」语义 ----

def open_ticket(c, device_id, source_id, mode="缓变", basis=None):
    body = {"device_id": device_id, "source_id": source_id, "mode": mode}
    if basis is not None:
        body["target_basis"] = basis
    return c.post("/api/校时单", json=body)


def slew(c, ticket_id, apply_ms=500):
    return c.post(f"/api/拧表/{ticket_id}", json={"apply_ms": apply_ms})


def close(c, ticket_id):
    return c.post(f"/api/校时单/{ticket_id}/收口")


def rollback(c, ticket_id):
    return c.post(f"/api/校时单/{ticket_id}/失败回滚")


def device(c, device_id):
    return c.get(f"/api/设备/{device_id}").json()


def tickets(c):
    return c.get("/api/校时单").json()


def review(c, device_id):
    return c.get(f"/api/校时单/目标复核/{device_id}").json()


def slew_rows(c):
    return c.get("/api/拧表").json()


def stamp(c, device_id, payload="现场事件"):
    return c.post("/api/写戳", json={"device_id": device_id, "payload": payload})


def set_local(c, device_id, local_ms):
    return c.patch(f"/api/设备/{device_id}", json={"local_ms": local_ms})


def set_offset(c, source_id, offset_ms):
    return c.patch(f"/api/源钟/{source_id}", json={"offset_ms": offset_ms})


@pytest.fixture
def api():
    """把薄封装收敛成一个对象，测试里写 api.open(...)。"""
    class _Api:
        open = staticmethod(open_ticket)
        slew = staticmethod(slew)
        close = staticmethod(close)
        rollback = staticmethod(rollback)
        device = staticmethod(device)
        tickets = staticmethod(tickets)
        review = staticmethod(review)
        slew_rows = staticmethod(slew_rows)
        stamp = staticmethod(stamp)
        set_local = staticmethod(set_local)
        set_offset = staticmethod(set_offset)

    return _Api()


@pytest.fixture
def ids(client):
    """种子库的两台设备、两个源钟 id。"""
    d = client.get("/api/设备").json()
    s = client.get("/api/源钟").json()
    return {"d1": d[0]["id"], "d2": d[1]["id"], "s1": s[0]["id"], "s2": s[1]["id"]}
