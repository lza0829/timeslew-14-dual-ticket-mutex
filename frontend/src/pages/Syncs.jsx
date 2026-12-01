import React, { useEffect, useState } from "react";
import { api } from "../api";

const BASIS = ["现读", "对齐旧单"];

export default function Syncs() {
  const [rows, setRows] = useState([]);
  const [devices, setDevices] = useState([]);
  const [sources, setSources] = useState([]);
  const [deviceId, setDeviceId] = useState(1);
  const [sourceId, setSourceId] = useState(1);
  const [mode, setMode] = useState("缓变");
  const [basis, setBasis] = useState("现读");
  const [err, setErr] = useState("");
  const [ok, setOk] = useState("");

  const load = () =>
    Promise.all([api("/校时单"), api("/设备"), api("/源钟")])
      .then(([a, b, c]) => {
        setRows(a);
        setDevices(b);
        setSources(c);
        if (b[0]) setDeviceId(b[0].id);
        if (c[0]) setSourceId(c[0].id);
      })
      .catch((e) => setErr(String(e.message || e)));

  useEffect(() => {
    load();
  }, []);

  // 当前选中设备的在途单：决定是否需要显式声明口径，以及提示旧单目标
  const openForDevice = rows.filter((t) => t.device_id === deviceId && t.status === "在途");
  const reopen = openForDevice.length > 0;
  const latestOpen = openForDevice[0]; // 列表按 id 倒序，第一条即最近在途单
  const currentDevice = devices.find((d) => d.id === deviceId);
  const currentSource = sources.find((s) => s.id === sourceId);
  const previewCurrent =
    currentDevice && currentSource ? currentDevice.local_ms + currentSource.offset_ms : null;

  const submit = () => {
    setErr("");
    setOk("");
    const payload = { device_id: deviceId, source_id: sourceId, mode };
    // 再开第二张必须带口径；首张单后端默认现读，带上也无妨
    if (reopen) payload.target_basis = basis;
    api("/校时单", { method: "POST", body: JSON.stringify(payload) })
      .then((t) => {
        setOk(`已开单 #${t.id}：口径=${t.target_basis}，目标=${t.target_ms}ms`);
        load();
      })
      .catch((e) => setErr(String(e.message || e)));
  };

  return (
    <div>
      <h1>校时单</h1>
      <div className="card" style={{ marginTop: "0.8rem" }}>
        <div className="row">
          <select value={deviceId} onChange={(e) => setDeviceId(Number(e.target.value))}>
            {devices.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}（现读 {d.local_ms}）
              </option>
            ))}
          </select>
          <select value={sourceId} onChange={(e) => setSourceId(Number(e.target.value))}>
            {sources.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}（偏移 {s.offset_ms}）
              </option>
            ))}
          </select>
          <select value={mode} onChange={(e) => setMode(e.target.value)}>
            <option>缓变</option>
            <option>步进</option>
          </select>
          <button className="primary" onClick={submit}>
            开校时单
          </button>
        </div>

        {reopen && (
          <div className="card" style={{ marginTop: "0.8rem", background: "#f8efd9", borderColor: "#d4b27a" }}>
            <div className="metric-label">
              该设备已有 {openForDevice.length} 张在途单（最近 #{latestOpen.id}）。再开第二张必须显式选 target 真源，混用即错账：
            </div>
            <div className="row">
              <label className="row" style={{ gap: "0.35rem" }}>
                <input
                  type="radio"
                  name="basis"
                  checked={basis === "现读"}
                  onChange={() => setBasis("现读")}
                />
                <span>
                  <strong>现读</strong>：锁开单瞬间设备现读 {currentDevice?.local_ms} + 源偏移{" "}
                  {currentSource?.offset_ms} → 目标 <span className="mono">{previewCurrent}</span>
                </span>
              </label>
              <label className="row" style={{ gap: "0.35rem" }}>
                <input
                  type="radio"
                  name="basis"
                  checked={basis === "对齐旧单"}
                  onChange={() => setBasis("对齐旧单")}
                />
                <span>
                  <strong>对齐旧单</strong>：续用 #{latestOpen.id} 未完成 target{" "}
                  <span className="mono">{latestOpen.target_ms}</span>（同目标续拧，现读拧花不改新单）
                </span>
              </label>
            </div>
          </div>
        )}
      </div>

      <table style={{ marginTop: "1rem" }}>
        <thead>
          <tr>
            <th>ID</th>
            <th>设备</th>
            <th>模式</th>
            <th>状态</th>
            <th>目标ms</th>
            <th>目标真源</th>
            <th>续拧旧单</th>
            <th>锁存现读</th>
            <th>动作</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((t) => (
            <tr key={t.id}>
              <td>{t.id}</td>
              <td>{t.device_id}</td>
              <td>{t.mode}</td>
              <td>{t.status}</td>
              <td className="mono">{t.target_ms}</td>
              <td>
                <span className={t.target_basis === "对齐旧单" ? "badge busy" : "badge ok"}>
                  {t.target_basis}
                </span>
              </td>
              <td>{t.parent_ticket_id ? `#${t.parent_ticket_id}` : "—"}</td>
              <td className="mono">{t.locked_local_ms ?? "—"}</td>
              <td className="row">
                <button
                  disabled={t.status !== "在途"}
                  onClick={() =>
                    api(`/校时单/${t.id}/收口`, { method: "POST" })
                      .then(load)
                      .catch((e) => setErr(String(e.message || e)))
                  }
                >
                  收口
                </button>
                <button
                  className="warn"
                  disabled={t.status !== "在途"}
                  onClick={() =>
                    api(`/校时单/${t.id}/失败回滚`, { method: "POST" })
                      .then(load)
                      .catch((e) => setErr(String(e.message || e)))
                  }
                >
                  回滚
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {ok && <div className="badge ok" style={{ marginTop: "0.8rem", display: "inline-block" }}>{ok}</div>}
      {err && <div className="err">{err}</div>}
    </div>
  );
}
