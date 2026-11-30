import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Syncs() {
  const [rows, setRows] = useState([]);
  const [devices, setDevices] = useState([]);
  const [sources, setSources] = useState([]);
  const [deviceId, setDeviceId] = useState(1);
  const [sourceId, setSourceId] = useState(1);
  const [mode, setMode] = useState("缓变");
  const [err, setErr] = useState("");
  const load = () => Promise.all([api("/校时单"), api("/设备"), api("/源钟")]).then(([a, b, c]) => { setRows(a); setDevices(b); setSources(c); if (b[0]) setDeviceId(b[0].id); if (c[0]) setSourceId(c[0].id); }).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  return (
    <div>
      <h1>校时单</h1>
      <div className="card" style={{ marginTop: "0.8rem" }}>
        <div className="row">
          <select value={deviceId} onChange={(e) => setDeviceId(Number(e.target.value))}>{devices.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select>
          <select value={sourceId} onChange={(e) => setSourceId(Number(e.target.value))}>{sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
          <select value={mode} onChange={(e) => setMode(e.target.value)}><option>缓变</option><option>步进</option></select>
          <button className="primary" onClick={() => api("/校时单", { method: "POST", body: JSON.stringify({ device_id: deviceId, source_id: sourceId, mode }) }).then(load).catch((e) => setErr(String(e.message || e)))}>开校时单</button>
        </div>
      </div>
      <table style={{ marginTop: "1rem" }}>
        <thead><tr><th>ID</th><th>设备</th><th>模式</th><th>状态</th><th>目标ms</th><th>动作</th></tr></thead>
        <tbody>
          {rows.map((t) => (
            <tr key={t.id}>
              <td>{t.id}</td><td>{t.device_id}</td><td>{t.mode}</td><td>{t.status}</td><td>{t.target_ms}</td>
              <td className="row">
                <button disabled={t.status !== "在途"} onClick={() => api(`/校时单/${t.id}/收口`, { method: "POST" }).then(load).catch((e) => setErr(String(e.message || e)))}>收口</button>
                <button className="warn" disabled={t.status !== "在途"} onClick={() => api(`/校时单/${t.id}/失败回滚`, { method: "POST" }).then(load).catch((e) => setErr(String(e.message || e)))}>回滚</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {err && <div className="err">{err}</div>}
    </div>
  );
}
