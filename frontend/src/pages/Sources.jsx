import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Sources() {
  const [rows, setRows] = useState([]);
  const [err, setErr] = useState("");
  const load = () => api("/源钟").then(setRows).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  return (
    <div>
      <h1>源钟旁读</h1>
      <p className="lead">参考源可达性、偏移与权重。</p>
      <div className="grid">
        {rows.map((s) => (
          <div className="card" key={s.id}>
            <h2>{s.name}</h2>
            <div className="metric-label">偏移</div>
            <div className="metric">{s.offset_ms} ms</div>
            <div className="row">
              <span className="badge">权重 {s.weight}</span>
              <span className={s.reachable ? "badge ok" : "badge warn"}>{s.reachable ? "可达" : "不可达"}</span>
            </div>
            <div className="row">
              <button onClick={() => api(`/源钟/${s.id}`, { method: "PATCH", body: JSON.stringify({ reachable: s.reachable ? 0 : 1 }) }).then(load).catch((e) => setErr(String(e.message || e)))}>{s.reachable ? "置不可达" : "置可达"}</button>
              <button onClick={() => api(`/源钟/${s.id}`, { method: "PATCH", body: JSON.stringify({ offset_ms: s.offset_ms + 20 }) }).then(load).catch((e) => setErr(String(e.message || e)))}>偏移 +20ms</button>
            </div>
          </div>
        ))}
      </div>
      {err && <div className="err">{err}</div>}
    </div>
  );
}
