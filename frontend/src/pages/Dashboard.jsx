import { useEffect, useState } from "react";
import { api } from "../api";

const Bar = ({ value, max, warn }) => (
  <div className="bar"><i className={warn ? "warn" : ""} style={{ width: `${Math.min(100, (100 * value) / (max || 1))}%` }} /></div>
);

export default function Dashboard() {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get("/analytics").then(setD).catch((e) => setErr(e.message)); }, []);
  if (err) return <div className="alert error">{err}</div>;
  if (!d) return <p>Loading…</p>;
  const done = d.required_periods ? Math.round((100 * d.scheduled_periods) / d.required_periods) : 0;

  return (
    <>
      <h2>Dashboard</h2>
      <div className="stats">
        <div><b>{d.counts.faculty}</b>Faculty</div>
        <div><b>{d.counts.sections}</b>Sections</div>
        <div><b>{d.counts.subjects}</b>Subjects</div>
        <div><b>{d.counts.rooms}</b>Rooms and labs</div>
        <div><b>{done}%</b>Classes scheduled ({d.scheduled_periods} of {d.required_periods})</div>
        <div className={d.conflicts ? "bad" : "good"}><b>{d.conflicts}</b>Clashes</div>
      </div>

      <div className="cols">
        <section className="panel">
          <h3>Faculty workload</h3>
          {d.faculty_workload.length === 0 && <p className="muted">Add faculty to see their weekly hours.</p>}
          {d.faculty_workload.map((f) => (
            <div className="meter" key={f.name}>
              <span>{f.name}</span><Bar value={f.hours} max={f.max_hours} warn={f.hours > f.max_hours} />
              <small>{f.hours} / {f.max_hours} h</small>
            </div>
          ))}
        </section>
        <section className="panel">
          <h3>Room utilization</h3>
          {d.room_utilization.length === 0 && <p className="muted">Add rooms to see how much they are used.</p>}
          {d.room_utilization.map((r) => (
            <div className="meter" key={r.name}>
              <span>{r.name}</span><Bar value={r.percent} max={100} />
              <small>{r.percent}%</small>
            </div>
          ))}
        </section>
      </div>

      <section className="panel">
        <h3>Last generation</h3>
        {d.last_run ? (
          <p>
            <b>{d.last_run.status}</b>: {d.last_run.sessions} classes placed in {d.last_run.wall_time}s
            {d.last_run.objective != null && <> (penalty score {d.last_run.objective}; lower is better)</>}.
            {d.last_run.message && <> {d.last_run.message}</>}
          </p>
        ) : <p className="muted">No timetable has been generated yet. Go to Generate to create one.</p>}
      </section>
    </>
  );
}
