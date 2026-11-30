import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Stamps() {
  const [rows, setRows] = useState([]);
  const [devices, setDevices] = useState([]);
  const [deviceId, setDeviceId] = useState(1);
  const [err, setErr] = useState("");
  const load = () => Promise.all([api("/写戳"), api("/设备")]).then(([a, b]) => { setRows(a); setDevices(b); if (b[0]) setDeviceId(b[0].id); }).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  return (
    <div>
      <h1>在途写戳</h1>
      <p className="muted">校时窗内业务写时间戳：跟旧钟还是跟新钟，看钟规。</p>
      <div className="row" style={{ marginTop: "0.8rem" }}>
        <select value={deviceId} onChange={(e) => setDeviceId(Number(e.target.value))}>{devices.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select>
        <button className="primary" onClick={() => api("/写戳", { method: "POST", body: JSON.stringify({ device_id: deviceId, payload: "现场事件" }) }).then(load).catch((e) => setErr(String(e.message || e)))}>写下一条戳</button>
      </div>
      <table style={{ marginTop: "1rem" }}>
        <thead><tr><th>ID</th><th>设备</th><th>戳ms</th><th>跟随</th><th>单</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.id}><td>{r.id}</td><td>{r.device_id}</td><td>{r.stamp_ms}</td><td>{r.follow}</td><td>{r.ticket_id || "-"}</td></tr>)}</tbody>
      </table>
      {err && <div className="err">{err}</div>}
    </div>
  );
}
