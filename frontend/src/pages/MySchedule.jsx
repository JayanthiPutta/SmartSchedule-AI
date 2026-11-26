import { useEffect, useState } from "react";
import { api, qs } from "../api";
import { useAuth } from "../auth";
import TimetableGrid from "../components/TimetableGrid";

export default function MySchedule() {
  const { user } = useAuth();
  const isFaculty = user.role === "faculty";
  const [settings, setSettings] = useState(null);
  const [sections, setSections] = useState([]);
  const [section, setSection] = useState("");
  const [entries, setEntries] = useState([]);
  const [maxHours, setMaxHours] = useState(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    api.get("/settings").then(setSettings);
    if (isFaculty) {
      api.get("/sections").then(setSections);
      api.get("/faculty").then((f) => setMaxHours(f.find((x) => x.id === user.faculty_id)?.max_hours ?? null));
    }
  }, [isFaculty, user.faculty_id]);

  useEffect(() => {
    api.get(`/timetable${qs({ section_id: section })}`).then(setEntries).catch((e) => setErr(e.message));
  }, [section]);

  if (!settings) return <p>Loading…</p>;
  const own = isFaculty && !section;
  const download = () =>
    api.download(`/timetable/pdf${qs({ section_id: section || (isFaculty ? "" : user.section_id), faculty_id: own ? user.faculty_id : "" })}`, "timetable.pdf")
      .catch((e) => setErr(e.message));

  return (
    <>
      <h2>{isFaculty ? (own ? "My teaching schedule" : "Section timetable") : "My class timetable"}</h2>
      <div className="toolbar">
        {isFaculty && (
          <select value={section} onChange={(e) => setSection(e.target.value)} aria-label="View a section instead">
            <option value="">My own schedule</option>
            {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        )}
        <button onClick={download} disabled={!entries.length}>Download PDF</button>
        {own && <span className="chip">{entries.length}{maxHours ? ` of ${maxHours}` : ""} hours this week</span>}
      </div>
      {err && <div className="alert error">{err}</div>}
      {entries.length === 0 ? (
        <p className="muted">Your timetable has not been published yet. Check back after the administrator generates it.</p>
      ) : (
        <TimetableGrid entries={entries} settings={settings} secondary={(e) => (own ? `${e.section} · ${e.room}` : `${e.faculty} · ${e.room}`)} />
      )}
    </>
  );
}
