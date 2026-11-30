import React from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import Devices from "./pages/Devices";
import Sources from "./pages/Sources";
import Syncs from "./pages/Syncs";
import Steps from "./pages/Steps";
import Slews from "./pages/Slews";
import Stamps from "./pages/Stamps";
import Drifts from "./pages/Drifts";
import Align from "./pages/Align";
import Rules from "./pages/Rules";

const links = [
  ["/", "设备钟册"],
  ["/sources", "源钟旁读"],
  ["/syncs", "校时单"],
  ["/steps", "拨表轨"],
  ["/slews", "拧表轨"],
  ["/stamps", "在途写戳"],
  ["/drifts", "漂移册"],
  ["/align", "对读屏"],
  ["/rules", "钟规"],
];

export default function App() {
  return (
    <div className="shell">
      <header className="masthead">
        <div className="brand-row">
          <div>
            <div className="brand">校时楔</div>
            <div className="brand-en">timeslew</div>
          </div>
          <p className="tagline">本地钟飘了：瞬间拨准，还是慢慢拧回；校时当中写下的戳，要跟谁。</p>
        </div>
        <nav className="top-nav">
          {links.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "on" : "")}>
              {label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="pane">
        <Routes>
          <Route path="/" element={<Devices />} />
          <Route path="/sources" element={<Sources />} />
          <Route path="/syncs" element={<Syncs />} />
          <Route path="/steps" element={<Steps />} />
          <Route path="/slews" element={<Slews />} />
          <Route path="/stamps" element={<Stamps />} />
          <Route path="/drifts" element={<Drifts />} />
          <Route path="/align" element={<Align />} />
          <Route path="/rules" element={<Rules />} />
        </Routes>
      </main>
    </div>
  );
}
