import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Devices() {
  const [rows, setRows] = useState([]);
  const [err, setErr] = useState("");
  const load = () => api("/设备").then(setRows).catch((e) => setErr(String(e.message || e)));
  useEffect(() => {
    load();
  }, []);
  return (
    <div>
      <h1>设备钟册</h1>
      <p className="lead">每台边缘设备的本地钟读数、漂移与校时状态。</p>
      <div className="grid">
        {rows.map((d) => (
          <div className="card" key={d.id}>
            <h2>{d.name}</h2>
            <div className="metric-label">本地钟</div>
            <div className="metric">{d.local_ms} ms</div>
            <div className="row" style={{ marginTop: "0.55rem" }}>
              <span className="badge">漂移 {d.drift_ppm} ppm</span>
              <span className={d.sync_state === "校时中" ? "badge busy" : "badge ok"}>{d.sync_state}</span>
            </div>
            <div className="muted" style={{ marginTop: "0.55rem" }}>
              {d.note}
            </div>
            <div className="row">
              <button
                onClick={() =>
                  api(`/设备/${d.id}`, {
                    method: "PATCH",
                    body: JSON.stringify({ local_ms: d.local_ms - 500 }),
                  })
                    .then(load)
                    .catch((e) => setErr(String(e.message || e)))
                }
              >
                本地再慢 500ms
              </button>
              <button
                className="warn"
                onClick={() =>
                  api(`/设备/${d.id}/退役`, { method: "POST" })
                    .then(load)
                    .catch((e) => setErr(String(e.message || e)))
                }
              >
                退役
              </button>
            </div>
          </div>
        ))}
      </div>
      {err && <div className="err">{err}</div>}
    </div>
  );
}
