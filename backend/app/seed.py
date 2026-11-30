from __future__ import annotations
from datetime import datetime, timezone
from app.db import db, init_schema


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def seed_if_empty() -> None:
    with db() as conn:
        init_schema(conn)
        n = conn.execute("SELECT COUNT(*) AS c FROM devices").fetchone()["c"]
        if n:
            return
        base = 1_700_000_000_000
        conn.execute(
            "INSERT INTO devices(name, local_ms, drift_ppm, sync_state, note) VALUES (?,?,?,?,?)",
            ("边缘门禁-A", base - 3200, 180, "空闲", "本地钟慢约 3.2 秒"),
        )
        conn.execute(
            "INSERT INTO devices(name, local_ms, drift_ppm, sync_state, note) VALUES (?,?,?,?,?)",
            ("仓温探针-B", base + 900, -60, "空闲", "本地钟快约 0.9 秒"),
        )
        conn.execute(
            "INSERT INTO sources(name, reachable, offset_ms, weight) VALUES (?,?,?,?)",
            ("厂区主源", 1, 0, 10),
        )
        conn.execute(
            "INSERT INTO sources(name, reachable, offset_ms, weight) VALUES (?,?,?,?)",
            ("备路卫星源", 1, 40, 3),
        )
        conn.execute(
            "INSERT INTO clock_rules(id, default_mode, step_threshold_ms, slew_rate_ppm, stamp_follow) VALUES (1,?,?,?,?)",
            ("缓变", 5000, 200, "跟新钟"),
        )
        conn.execute(
            "INSERT INTO align_bucket(kind, ref_id, projection, at) VALUES (?,?,?,?)",
            ("设备", 1, "本地慢 3200ms / 空闲", _now()),
        )
