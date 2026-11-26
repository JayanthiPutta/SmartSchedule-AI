import { useCallback, useEffect, useState } from "react";
import { api, qs } from "../api";
import TimetableGrid from "../components/TimetableGrid";

const VIEWS = { section_id: "Section", faculty_id: "Faculty", room_id: "Room" };
const LISTS = { section_id: "sections", faculty_id: "faculty", room_id: "rooms" };
const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

export default function Timetable() {
  const [view, setView] = useState("section_id");
  const [lists, setLists] = useState({ sections: [], faculty: [], rooms: [] });
  const [settings, setSettings] = useState(null);
  const [target, setTarget] = useState("");
  const [entries, setEntries] = useState([]);
  const [q, setQ] = useState("");
  const [found, setFound] = useState(null);
  const [sel, setSel] = useState(null);
  const [swapping, setSwapping] = useState(false);
  const [move, setMove] = useState({ day: 0, period: 0, room_id: "" });
  const [teacher, setTeacher] = useState("");
  const [msg, setMsg] = useState(null);

  useEffect(() => {
    Promise.all([api.get("/sections"), api.get("/faculty"), api.get("/rooms"), api.get("/settings")]).then(([sections, faculty, rooms, s]) => {
      setLists({ sections, faculty, rooms }); setSettings(s);
      if (sections[0]) setTarget(String(sections[0].id));
    });
  }, []);

  const refresh = useCallback(async () => {
    if (!target) return setEntries([]);
    setEntries(await api.get(`/timetable${qs({ [view]: target })}`));
  }, [view, target]);
  useEffect(() => { refresh().catch((e) => setMsg({ error: e.message })); setSel(null); setSwapping(false); }, [refresh]);

  useEffect(() => {
    if (!q.trim()) return setFound(null);
    const t = setTimeout(() => api.get(`/timetable${qs({ q })}`).then(setFound), 250);
    return () => clearTimeout(t);
  }, [q]);

  const changeView = (v) => {
    setView(v);
    const first = lists[LISTS[v]][0];
    setTarget(first ? String(first.id) : "");
  };

  const run = async (fn, ok) => {
    try { await fn(); setMsg({ ok }); setSel(null); setSwapping(false); await refresh(); }
    catch (e) { setMsg({ error: e.message }); setSwapping(false); }
  };
  const pick = (e) => {
    if (swapping && sel) {
      if (e.id === sel.id) return setSwapping(false);
      return run(() => api.post("/timetable/swap", { entry_a: sel.id, entry_b: e.id }), "Classes swapped.");
    }
    setSel(e); setMove({ day: e.day, period: e.period, room_id: e.room_id }); setTeacher(String(e.faculty_id)); setMsg(null);
  };
  const secondary = (e) =>
    view === "faculty_id" ? `${e.section} · ${e.room}` : view === "room_id" ? `${e.section} · ${e.faculty}` : `${e.faculty} · ${e.room}`;

  if (!settings) return <p>Loading…</p>;

  return (
    <>
      <h2>Timetables</h2>
      <div className="toolbar">
        <div className="tabs">
          {Object.entries(VIEWS).map(([k, l]) => <button key={k} className={k === view ? "on" : ""} onClick={() => changeView(k)}>{l}</button>)}
        </div>
        <select value={target} onChange={(e) => setTarget(e.target.value)} aria-label={`Choose ${VIEWS[view].toLowerCase()}`}>
          {lists[LISTS[view]].map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
        <button disabled={!target} onClick={() => api.download(`/timetable/pdf${qs({ [view]: target })}`, "timetable.pdf").catch((e) => setMsg({ error: e.message }))}>Export PDF</button>
        <button onClick={() => api.download("/timetable/pdf-all", "all-sections-timetable.pdf").catch((e) => setMsg({ error: e.message }))}>PDF of all sections</button>
        <input className="search" type="search" placeholder="Search subject, faculty, section or room" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>

      {msg?.error && <div className="alert error" role="alert">{msg.error}</div>}
      {msg?.ok && <div className="alert ok" role="status">{msg.ok}</div>}

      {found && (
        <div className="tablewrap">
          <table className="data">
            <thead><tr><th>Day</th><th>Period</th><th>Subject</th><th>Faculty</th><th>Section</th><th>Room</th></tr></thead>
            <tbody>
              {found.length === 0 && <tr><td colSpan="6" className="muted">No classes match “{q}”.</td></tr>}
              {found.map((e) => <tr key={e.id}><td>{DAY_NAMES[e.day]}</td><td>{e.period + 1}</td><td>{e.subject_code} {e.subject}</td><td>{e.faculty}</td><td>{e.section}</td><td>{e.room}</td></tr>)}
            </tbody>
          </table>
        </div>
      )}

      <p className="hint">
        {swapping ? <b>Swap mode: now click the class you want to swap with.</b> : <>To edit, <b>click any class</b> in the timetable: you can move it, swap it with another class, change its teacher or remove it.</>}
      </p>

      {entries.length === 0 && target ? (
        <p className="muted">No classes yet for this selection. Generate a timetable first.</p>
      ) : (
        <TimetableGrid entries={entries} settings={settings} secondary={secondary} onSelect={pick} selectedId={sel?.id} />
      )}

      {sel && (
        <section className="panel">
          <h3>{sel.is_elective ? `${sel.group_name}: ${sel.subject}` : sel.subject} <small>{sel.section} · {sel.faculty} · {DAY_NAMES[sel.day]} period {sel.period + 1} · {sel.room}</small></h3>
          {sel.is_elective && <p className="muted">This is an elective period. Moving or removing it affects every option running in this slot. Choose a room to change only this option's room.</p>}

          <div className="editblock">
            <h4>Move to another slot</h4>
            <div className="row">
              <label>Day<select value={move.day} onChange={(e) => setMove({ ...move, day: +e.target.value })}>
                {Array.from({ length: settings.days_per_week }, (_, d) => <option key={d} value={d}>{DAY_NAMES[d]}</option>)}</select></label>
              <label>Period<select value={move.period} onChange={(e) => setMove({ ...move, period: +e.target.value })}>
                {Array.from({ length: settings.periods_per_day }, (_, p) => <option key={p} value={p}>{p + 1}</option>)}</select></label>
              <label>Room<select value={move.room_id} onChange={(e) => setMove({ ...move, room_id: +e.target.value })}>
                {lists.rooms.map((r) => <option key={r.id} value={r.id}>{r.name} ({r.capacity})</option>)}</select></label>
              <button className="primary" onClick={() => run(() => api.put(`/timetable/entries/${sel.id}`, move), "Class moved.")}>Move</button>
            </div>
          </div>

          <div className="editblock">
            <h4>Swap with another class</h4>
            <div className="row">
              <button onClick={() => setSwapping(true)} disabled={swapping}>Choose class to swap with</button>
              <span className="muted">Exchanges the two time slots. Each class keeps its room.</span>
            </div>
          </div>

          <div className="editblock">
            <h4>Change teacher</h4>
            <div className="row">
              <label>New teacher<select value={teacher} onChange={(e) => setTeacher(e.target.value)}>
                {lists.faculty.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}</select></label>
              <button onClick={() => run(() => api.put(`/timetable/entries/${sel.id}/teacher`, { faculty_id: +teacher }), "Teacher changed.")}
                disabled={+teacher === sel.faculty_id}>Change teacher</button>
              <span className="muted">Applies to every period of this subject for this section.</span>
            </div>
          </div>

          <div className="row">
            <button className="danger" onClick={() => run(() => api.del(`/timetable/entries/${sel.id}`), "Class removed.")}>Remove class</button>
            <button onClick={() => { setSel(null); setSwapping(false); }}>Close</button>
          </div>
          <p className="muted">Every change is checked for clashes (teacher, section, room), teacher availability, room type and size. Lab blocks move together.</p>
        </section>
      )}
    </>
  );
}
