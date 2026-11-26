import { Navigate, NavLink, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Manage from "./pages/Manage";
import Generate from "./pages/Generate";
import Timetable from "./pages/Timetable";
import MySchedule from "./pages/MySchedule";

const NAV = {
  admin: [["/dashboard", "Dashboard"], ["/data", "Academic data"], ["/generate", "Generate"], ["/timetable", "Timetables"]],
  faculty: [["/my", "My schedule"]],
  student: [["/my", "My timetable"]],
};

export default function App() {
  const { user, ready, logout } = useAuth();
  if (!ready) return <div className="boot">Loading…</div>;
  if (!user) return <Login />;
  const home = user.role === "admin" ? "/dashboard" : "/my";
  return (
    <div className="shell">
      <aside className="side">
        <div className="brand">SmartSchedule<span>AI</span></div>
        <nav>{NAV[user.role].map(([to, label]) => <NavLink key={to} to={to}>{label}</NavLink>)}</nav>
        <div className="who">
          <strong>{user.full_name || user.username}</strong>
          <small>{user.role}</small>
          <button className="ghost" onClick={logout}>Sign out</button>
        </div>
      </aside>
      <main className="main">
        <Routes>
          {user.role === "admin" ? (
            <>
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/data" element={<Manage />} />
              <Route path="/generate" element={<Generate />} />
              <Route path="/timetable" element={<Timetable />} />
            </>
          ) : (
            <Route path="/my" element={<MySchedule />} />
          )}
          <Route path="*" element={<Navigate to={home} replace />} />
        </Routes>
      </main>
    </div>
  );
}
