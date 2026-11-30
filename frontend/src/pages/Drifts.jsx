import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Drifts() {
  const [rows, setRows] = useState([]);
  const [devices, setDevices] = useState([]);
  const [deviceId, setDeviceId] = useState(1);
  const [err, setErr] = useState("");
  const load = () => Promise.all([api("/漂移"), api("/设备")]).then(([a, b]) => { setRows(a); setDevices(b); if (b[0]) setDeviceId(b[0].id); }).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  return (
    <div>
      <h1>漂移册</h1>
      <p className="muted">可核的漂移缺口，不是报表看板。</p>
      <div className="row" style={{ marginTop: "0.8rem" }}>
        <select value={deviceId} onChange={(e) => setDeviceId(Number(e.target.value))}>{devices.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select>
        <button className="primary" onClick={() => api("/漂移", { method: "POST", body: JSON.stringify({ device_id: deviceId, gap_ms: 1200, note: "巡检发现" }) }).then(load).catch((e) => setErr(String(e.message || e)))}>登记漂移</button>
      </div>
      <table style={{ marginTop: "1rem" }}>
        <thead><tr><th>ID</th><th>设备</th><th>缺口ms</th><th>状态</th><th>动作</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.id}>
            <td>{r.id}</td><td>{r.device_id}</td><td>{r.gap_ms}</td><td>{r.status}</td>
            <td><button disabled={r.status !== "待核"} onClick={() => api(`/漂移/${r.id}/关闭`, { method: "POST" }).then(load).catch((e) => setErr(String(e.message || e)))}>关闭</button></td>
          </tr>
        ))}</tbody>
      </table>
      {err && <div className="err">{err}</div>}
    </div>
  );
}
