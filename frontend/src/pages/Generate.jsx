import { useEffect, useMemo, useState } from "react";
import { api } from "../api";

const AUTO = "auto";

export default function Generate() {
  const [settings, setSettings] = useState(null);
  const [d, setD] = useState({ sections: [], subjects: [], assignments: [], groups: [], options: [], rooms: [] });
  const [scope, setScope] = useState("all");          // all | year | pick
  const [year, setYear] = useState("");
  const [picked, setPicked] = useState([]);
  const [plan, setPlan] = useState({});                // section id -> room id (string) or "auto"
  const [timeLimit, setTimeLimit] = useState(30);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [msg, setMsg] = useState("");
  const [showHeading, setShowHeading] = useState(false);

  useEffect(() => {
    Promise.all([api.get("/settings"), api.get("/sections"), api.get("/subjects"), api.get("/assignments"),
                 api.get("/elective-groups"), api.get("/elective-options"), api.get("/rooms")])
      .then(([st, sections, subjects, assignments, groups, options, rooms]) => {
        setSettings(st); setD({ sections, subjects, assignments, groups, options, rooms });
        setYear(String(sections[0]?.year ?? ""));
        setPlan(Object.fromEntries(sections.map((s) => [s.id, s.home_room_id ? String(s.home_room_id) : AUTO])));
      });
  }, []);

  const years = useMemo(() => [...new Set(d.sections.map((s) => s.year))].sort((a, b) => a - b), [d.sections]);
  const selectedIds = useMemo(() => {
    if (scope === "all") return d.sections.map((s) => s.id);
    if (scope === "year") return d.sections.filter((s) => String(s.year) === String(year)).map((s) => s.id);
    return picked;
  }, [scope, year, picked, d.sections]);
  const theoryRooms = d.rooms.filter((r) => r.room_type === "theory");

  const overview = useMemo(() => {
    if (!settings) return [];
    const subj = Object.fromEntries(d.subjects.map((s) => [s.id, s]));
    return d.sections.map((s) => {
      const own = d.assignments.filter((a) => a.section_id === s.id);
      const groups = d.groups.filter((g) => (g.section_ids || []).includes(s.id));
      const hours = own.reduce((n, a) => n + (subj[a.subject_id]?.hours_per_week || 0), 0) + groups.reduce((n, g) => n + g.hours_per_week, 0);
      const capacity = settings.days_per_week * settings.periods_per_day;
      let status = "Ready";
      if (own.length + groups.length === 0) status = "Nothing to schedule";
      else if (hours > capacity) status = `Too many hours (${hours} of ${capacity})`;
      else if (hours === capacity) status = "Ready (week is completely full)";
      return { ...s, subjects: own.length, electives: groups.length, hours, status };
    });
  }, [d, settings]);

  if (!settings) return <p>Loading…</p>;
  const set = (k) => (e) => setSettings({ ...settings, [k]: +e.target.value });
  const setText = (k) => (e) => setSettings({ ...settings, [k]: e.target.value });
  const names = d.sections.filter((s) => selectedIds.includes(s.id)).map((s) => s.name);
  const togglePick = (id) => setPicked(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id]);
  const periodTimes = Array.from({ length: settings.periods_per_day }, (_, i) => (settings.period_times || [])[i] || "");

  const saveStructure = async () => {
    setMsg("");
    try {
      setSettings(await api.put("/settings", { ...settings, period_times: periodTimes }));
      setMsg("Saved.");
    } catch (e) { setMsg(e.message); }
  };
  const autoAll = () => setPlan(Object.fromEntries(d.sections.map((s) => [s.id, AUTO])));
  const run = async () => {
    setBusy(true); setResult(null);
    try {
      const room_plan = Object.fromEntries(selectedIds.map((id) => [id, plan[id] === AUTO ? null : +plan[id]]));
      setResult(await api.post("/timetable/generate", {
        time_limit: timeLimit, room_plan, section_ids: scope === "all" ? null : selectedIds,
      }));
      const secs = await api.get("/sections");
      setD((x) => ({ ...x, sections: secs }));
    } catch (e) { setResult({ success: false, status: "ERROR", problems: [e.message] }); }
    finally { setBusy(false); }
  };

  return (
    <>
      <h2>Generate timetable</h2>

      <section className="panel">
        <h3>1. Week structure and printed heading</h3>
        <div className="row">
          <label>Days per week<input type="number" min="1" max="6" value={settings.days_per_week} onChange={set("days_per_week")} /></label>
          <label>Periods per day<input type="number" min="2" max="10" value={settings.periods_per_day} onChange={set("periods_per_day")} /></label>
          <label>Lunch after period<input type="number" min="0" max="9" value={settings.break_after} onChange={set("break_after")} /></label>
          <button onClick={saveStructure}>Save</button>
          <button onClick={() => setShowHeading(!showHeading)}>{showHeading ? "Hide" : "Edit"} heading and timings</button>
        </div>
        {showHeading && (
          <div className="formgrid" style={{ marginTop: "1rem" }}>
            <label className="wide">Department line<input value={settings.department_name} onChange={setText("department_name")} /></label>
            <label className="wide">Title line (for example TIME TABLE FOR IV BTECH I SEMESTER)<input value={settings.title} onChange={setText("title")} /></label>
            <label className="wide">Session note<input value={settings.session_note} onChange={setText("session_note")} /></label>
            <label className="wide">Saturday note (printed in the Saturday row)<input value={settings.saturday_note} onChange={setText("saturday_note")} /></label>
            <label>Lunch time label<input value={settings.lunch_time} onChange={setText("lunch_time")} /></label>
            {periodTimes.map((t, i) => (
              <label key={i}>Period {i + 1} time
                <input value={t} onChange={(e) => setSettings({ ...settings, period_times: periodTimes.map((x, j) => (j === i ? e.target.value : x)) })} /></label>
            ))}
            <div className="row wide"><button className="primary" onClick={saveStructure}>Save heading and timings</button></div>
          </div>
        )}
        {msg && <p className="muted">{msg}</p>}
      </section>

      <section className="panel">
        <h3>2. Which sections?</h3>
        <div className="choices" role="radiogroup">
          <label className="choice"><input type="radio" name="scope" checked={scope === "all"} onChange={() => setScope("all")} />
            <span><b>All sections</b><small>Every year together, so no teacher is ever in two places</small></span></label>
          <label className="choice"><input type="radio" name="scope" checked={scope === "year"} onChange={() => setScope("year")} />
            <span><b>A whole year</b><small>All sections of one year</small></span></label>
          <label className="choice"><input type="radio" name="scope" checked={scope === "pick"} onChange={() => setScope("pick")} />
            <span><b>Selected sections</b><small>Pick one or more sections</small></span></label>
        </div>
        {scope === "year" && (
          <div className="row">
            <label>Year
              <select value={year} onChange={(e) => setYear(e.target.value)}>
                {years.map((y) => <option key={y} value={y}>Year {y} ({d.sections.filter((s) => s.year === y).length} sections)</option>)}
              </select>
            </label>
          </div>
        )}
        {scope === "pick" && (
          <div className="checks">
            {d.sections.map((s) => (
              <label key={s.id} className="check"><input type="checkbox" checked={picked.includes(s.id)} onChange={() => togglePick(s.id)} />
                {s.name} <small>Year {s.year}</small></label>
            ))}
          </div>
        )}
      </section>

      <section className="panel">
        <h3>3. Classrooms</h3>
        <p className="muted">Each section keeps <b>one classroom for the whole week</b>. Choose it yourself, or leave it on Auto and the system picks the best free rooms. Electives, which bring several classes together, use whichever rooms are free at that time. Your choice is remembered.</p>
        <div className="row"><button onClick={autoAll}>Set every section to Auto</button></div>
        <div className="tablewrap">
          <table className="data">
            <thead><tr><th>Section</th><th>Year</th><th>Students</th><th>Subjects</th><th>Electives</th><th>Periods / week</th><th>Classroom</th><th>Status</th></tr></thead>
            <tbody>
              {overview.length === 0 && <tr><td colSpan="8" className="muted">Add sections under Academic data first.</td></tr>}
              {overview.map((o) => (
                <tr key={o.id} className={selectedIds.includes(o.id) ? "" : "dim"}>
                  <td><b>{o.name}</b></td><td>{o.year}</td><td>{o.strength}</td><td>{o.subjects}</td><td>{o.electives}</td><td>{o.hours}</td>
                  <td>
                    <select value={plan[o.id] ?? AUTO} onChange={(e) => setPlan({ ...plan, [o.id]: e.target.value })} aria-label={`Classroom for ${o.name}`}>
                      <option value={AUTO}>Auto (system chooses)</option>
                      {theoryRooms.map((r) => <option key={r.id} value={r.id}>{r.name} ({r.capacity} seats)</option>)}
                    </select>
                  </td>
                  <td className={o.status.startsWith("Ready") ? "good" : "bad"}>{selectedIds.includes(o.id) ? o.status : "Not included"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <h3>4. Generate</h3>
        <div className="row">
          <label>Time limit (seconds)<input type="number" min="5" max="600" value={timeLimit} onChange={(e) => setTimeLimit(+e.target.value)} /></label>
          <button className="primary" onClick={run} disabled={busy || selectedIds.length === 0}>
            {busy ? "Optimizing… this can take up to the time limit" : `Generate for ${selectedIds.length} section${selectedIds.length === 1 ? "" : "s"}`}
          </button>
        </div>
        <p className="muted">
          {selectedIds.length ? <>This replaces the timetable of <b>{names.join(", ")}</b>. </> : "Choose at least one section. "}
          Other sections keep their timetable, and their teachers and rooms are treated as busy, so a teacher is never booked twice, even across years.
        </p>
        {result && (
          <div className={`alert ${result.success ? "ok" : "error"}`} role="status">
            {result.success ? (
              <>
                <b>Timetable generated for {result.scope.join(", ")}</b>: {result.entries_created} periods placed in {result.stats.wall_time}s ({result.status.toLowerCase()}). Open Timetables to view, edit or print it.
                {result.classrooms && Object.keys(result.classrooms).length > 0 && (
                  <div>Classrooms: {Object.entries(result.classrooms).map(([s, r]) => `${s} → ${r}`).join(", ")}</div>
                )}
              </>
            ) : (
              <><b>No timetable was created ({result.status}).</b>
                <ul>{result.problems.map((p, i) => <li key={i}>{p}</li>)}</ul></>
            )}
          </div>
        )}
      </section>
    </>
  );
}
