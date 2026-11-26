import { useCallback, useEffect, useState } from "react";
import { api } from "../api";

const THEORY_LAB = [["theory", "Theory"], ["lab", "Lab"]];
const ROLES = [["admin", "Administrator"], ["faculty", "Faculty"], ["student", "Student"]];

/*
 Each entity describes its fields.
   ref: dropdown filled from another entity      refFilter: limits which rows are offered
   show: (form) => bool   hides the field unless it applies (used for user roles)
   type "sections": tick-box list of sections    path: API path if different from /<key>
*/
const ENTITIES = {
  departments: { label: "Departments", fields: [{ k: "name", l: "Name" }, { k: "code", l: "Code" }] },
  faculty: {
    label: "Faculty",
    hint: "One faculty member can teach many sections. Mark the periods they are unavailable.",
    fields: [
      { k: "name", l: "Name" },
      { k: "department_id", l: "Department", ref: "departments" },
      { k: "max_hours", l: "Max hours per week", type: "number", def: 16 },
      { k: "unavailable", l: "Unavailable slots", type: "slots", def: [], hideInTable: true },
    ],
  },
  sections: {
    label: "Sections",
    hint: "The year lets you generate a whole year at once. The classroom of each section is chosen on the Generate page.",
    fields: [
      { k: "name", l: "Name" }, { k: "department_id", l: "Department", ref: "departments" },
      { k: "year", l: "Year", type: "number", def: 1 },
      { k: "strength", l: "Students", type: "number", def: 60 },
      { k: "class_teacher_id", l: "Class teacher", ref: "faculty", optional: true },
    ],
  },
  rooms: {
    label: "Rooms and labs",
    fields: [{ k: "name", l: "Name" }, { k: "capacity", l: "Capacity", type: "number", def: 60 },
             { k: "room_type", l: "Type", options: THEORY_LAB, def: "theory" }],
  },
  subjects: {
    label: "Subjects",
    hint: "Add every subject here, including elective subjects (HCI, SPM...) and activities such as Project Work or Counselling. For a lab, set how many periods one lab session lasts: it is always held in one go on a single day.",
    fields: [{ k: "code", l: "Code" }, { k: "name", l: "Name" }, { k: "department_id", l: "Department", ref: "departments" },
             { k: "hours_per_week", l: "Hours per week", type: "number", def: 3 },
             { k: "subject_type", l: "Type", options: THEORY_LAB, def: "theory" },
             { k: "block_hours", l: "Lab session length (periods in a row)", type: "number", optional: true, show: (f) => f.subject_type === "lab" }],
  },
  assignments: {
    label: "Teaching assignments",
    hint: "Compulsory subjects only: who teaches each subject to each section. Leave the teacher empty for activities such as Counselling. Do not list elective subjects here; they belong under Electives and Elective classes.",
    fields: [{ k: "subject_id", l: "Subject", ref: "subjects" }, { k: "section_id", l: "Section", ref: "sections" },
             { k: "faculty_id", l: "Teacher", ref: "faculty", optional: true }],
  },
  elective_groups: {
    label: "Electives", path: "/elective-groups",
    hint: "An elective is a period that several sections attend at the same time (for example Open Elective-1 for all four sections). Name it, set its hours per week and tick the sections. Then add its classes under Elective classes.",
    fields: [{ k: "name", l: "Elective name (e.g. Open Elective-1)" },
             { k: "hours_per_week", l: "Hours per week", type: "number", def: 4 },
             { k: "section_ids", l: "Sections that attend it together", type: "sections", def: [] }],
  },
  elective_options: {
    label: "Elective classes", path: "/elective-options",
    hint: "Each row is one class that runs during the elective period: a subject, its teacher and the sections whose students sit in it. HCI taught to everyone is one row (all sections); SPM split between two teachers is two rows (sections 1 and 2 for one teacher, 3 and 4 for the other). All rows of an elective run at the same time in different rooms. 'Students' is optional and only used to pick a big enough room.",
    fields: [{ k: "group_id", l: "Elective", ref: "elective_groups" }, { k: "subject_id", l: "Subject", ref: "subjects" },
             { k: "faculty_id", l: "Teacher", ref: "faculty" },
             { k: "section_ids", l: "Sections in this class (leave empty for all)", type: "sections", def: [], optional: true },
             { k: "strength", l: "Students in this class (optional)", type: "number", optional: true }],
  },
  backup: { label: "Backup & restore", special: true },
  users: {
    label: "User accounts", noEdit: true,
    hint: "Faculty accounts are linked to a faculty member (who may teach any sections). Student accounts are linked to one section.",
    fields: [{ k: "username", l: "Username" }, { k: "full_name", l: "Full name", optional: true },
             { k: "password", l: "Password (6+ characters)", type: "password", hideInTable: true },
             { k: "role", l: "Role", options: ROLES, def: "student" },
             { k: "faculty_id", l: "Faculty member", ref: "faculty", show: (f) => f.role === "faculty" },
             { k: "section_id", l: "Section", ref: "sections", show: (f) => f.role === "student" }],
  },
};

const pathOf = (k) => ENTITIES[k].path || `/${k}`;
const label = (kind, row) => (!row ? "" : kind === "subjects" ? `${row.code} ${row.name}` : row.name);

function SlotPicker({ value, onChange, settings }) {
  const has = (d, p) => value.some(([a, b]) => a === d && b === p);
  const toggle = (d, p) => onChange(has(d, p) ? value.filter(([a, b]) => !(a === d && b === p)) : [...value, [d, p]]);
  const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  return (
    <div className="slots" role="group" aria-label="Unavailable slots">
      {Array.from({ length: settings.days_per_week }, (_, d) => (
        <div key={d}><span>{days[d]}</span>
          {Array.from({ length: settings.periods_per_day }, (_, p) => (
            <button type="button" key={p} className={has(d, p) ? "off" : ""} aria-pressed={has(d, p)}
              onClick={() => toggle(d, p)} title={`${days[d]} period ${p + 1}`}>{p + 1}</button>
          ))}
        </div>
      ))}
      <small className="muted">Highlighted periods are unavailable.</small>
    </div>
  );
}

function SectionPicker({ value, onChange, sections }) {
  const toggle = (id) => onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id]);
  if (!sections.length) return <small className="muted">Add sections first.</small>;
  return (
    <div className="checks">
      {sections.map((s) => (
        <label key={s.id} className="check">
          <input type="checkbox" checked={value.includes(s.id)} onChange={() => toggle(s.id)} />
          {s.name} <small>Year {s.year}</small>
        </label>
      ))}
    </div>
  );
}

function BackupPanel() {
  const [msg, setMsg] = useState(null);
  const download = async () => {
    try {
      const data = await api.get("/data/backup");
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 1)], { type: "application/json" }));
      const a = Object.assign(document.createElement("a"), { href: url, download: "smartschedule-backup.json" });
      a.click(); URL.revokeObjectURL(url);
      setMsg({ ok: "Backup downloaded. Keep the file safe or send it to a colleague." });
    } catch (e) { setMsg({ error: e.message }); }
  };
  const restore = async (e) => {
    const file = e.target.files[0]; e.target.value = "";
    if (!file) return;
    if (!window.confirm("Restoring replaces ALL current data (subjects, teachers, sections, timetable, accounts) with the contents of this file. Continue?")) return;
    try {
      const res = await api.post("/data/restore", JSON.parse(await file.text()));
      setMsg({ ok: `Restored. Sign out and in again, then check Academic data. (${Object.entries(res.counts).map(([k, v]) => `${k}: ${v}`).join(", ")})` });
    } catch (err) { setMsg({ error: err.message || "That file could not be read." }); }
  };
  return (
    <section className="panel">
      <h3>Backup and restore</h3>
      <p className="muted">All your data is stored in one file on the computer running the backend: <b>backend/data/smartschedule.db</b>. It is kept between runs. To give a copy to someone else, download a backup here and let them restore it on their computer.</p>
      {msg?.ok && <div className="alert ok" role="status">{msg.ok}</div>}
      {msg?.error && <div className="alert error" role="alert">{msg.error}</div>}
      <div className="row">
        <button className="primary" onClick={download}>Download backup</button>
        <label className="filebtn">Restore from backup file<input type="file" accept=".json,application/json" onChange={restore} /></label>
      </div>
    </section>
  );
}

export default function Manage() {
  const [kind, setKind] = useState("departments");
  const [data, setData] = useState({});
  const [settings, setSettings] = useState({ days_per_week: 5, periods_per_day: 6 });
  const [form, setForm] = useState(null);
  const [error, setError] = useState("");
  const ent = ENTITIES[kind];

  const load = useCallback(async () => {
    const keys = Object.keys(ENTITIES).filter((k) => !ENTITIES[k].special);
    const res = await Promise.all(keys.map((k) => api.get(pathOf(k))));
    setData(Object.fromEntries(keys.map((k, i) => [k, res[i]])));
    setSettings(await api.get("/settings"));
  }, []);
  useEffect(() => { load().catch((e) => setError(e.message)); }, [load]);

  const visible = (f) => !f.show || f.show(form);
  const blank = () => Object.fromEntries(ent.fields.map((f) => [f.k, f.def ?? (f.options ? f.options[0][0] : "")]));
  const startNew = () => { setError(""); setForm({ id: null, ...blank() }); };
  const startEdit = (row) => { setError(""); setForm({ ...row }); };
  const switchKind = (k) => { setKind(k); setForm(null); setError(""); };

  const setField = (f, v) => {
    const next = { ...form, [f.k]: v };
    if (kind === "users" && f.k === "role") { next.faculty_id = ""; next.section_id = ""; } // links depend on the role
    setForm(next);
  };

  const save = async (e) => {
    e.preventDefault(); setError("");
    const body = {};
    for (const f of ent.fields) {
      const v = form[f.k];
      if (!visible(f)) { body[f.k] = null; continue; }
      if (f.type === "sections" && !f.optional && !(v || []).length) return setError("Choose at least one section.");
      body[f.k] = f.ref ? (v === "" || v == null ? null : +v)
        : f.type === "number" ? (v === "" || v == null ? (f.optional ? null : 0) : +v)
        : v === "" && f.optional ? null : v;
    }
    try {
      form.id ? await api.put(`${pathOf(kind)}/${form.id}`, body) : await api.post(pathOf(kind), body);
      setForm(null); await load();
    } catch (err) { setError(err.message); }
  };
  const remove = async (row) => {
    if (!window.confirm("Delete this entry? Related timetable classes are removed too.")) return;
    try { await api.del(`${pathOf(kind)}/${row.id}`); await load(); } catch (err) { setError(err.message); }
  };

  const rows = data[kind] || [];
  const cols = (ent.fields || []).filter((f) => !f.hideInTable);
  const show = (row, f) => {
    if (f.type === "sections" && f.optional && !(row[f.k] || []).length) return "All sections of the elective";
    if (f.type === "sections") return (row[f.k] || []).map((id) => (data.sections || []).find((s) => s.id === id)?.name).filter(Boolean).join(", ");
    if (f.ref) return label(f.ref, (data[f.ref] || []).find((r) => r.id === row[f.k])) || (f.optional ? "None" : "");
    if (f.options) return (f.options.find(([v]) => v === row[f.k]) || [])[1];
    return row[f.k] ?? "";
  };

  return (
    <>
      <h2>Academic data</h2>
      <div className="tabs" role="tablist">
        {Object.entries(ENTITIES).map(([k, v]) => (
          <button key={k} role="tab" aria-selected={k === kind} className={k === kind ? "on" : ""} onClick={() => switchKind(k)}>{v.label}</button>
        ))}
      </div>
      {ent.hint && <p className="muted">{ent.hint}</p>}
      {error && <div className="alert error" role="alert">{error}</div>}
      {ent.special ? <BackupPanel /> : <>

      {form ? (
        <form className="panel formgrid" onSubmit={save}>
          <h3>{form.id ? "Edit" : "Add"} {ent.label.toLowerCase()}</h3>
          {ent.fields.filter(visible).map((f) => (
            <label key={f.k} className={f.type === "slots" || f.type === "sections" ? "wide" : ""}>{f.l}
              {f.type === "slots" ? (
                <SlotPicker value={form[f.k] || []} settings={settings} onChange={(v) => setField(f, v)} />
              ) : f.type === "sections" ? (
                <SectionPicker value={form[f.k] || []} sections={data.sections || []} onChange={(v) => setField(f, v)} />
              ) : f.ref ? (
                <select value={form[f.k] ?? ""} required={!f.optional} onChange={(e) => setField(f, e.target.value)}>
                  <option value="">{f.optional ? "None" : "Choose…"}</option>
                  {(data[f.ref] || []).filter(f.refFilter || (() => true)).map((r) => <option key={r.id} value={r.id}>{label(f.ref, r)}</option>)}
                </select>
              ) : f.options ? (
                <select value={form[f.k]} onChange={(e) => setField(f, e.target.value)}>
                  {f.options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                </select>
              ) : (
                <input type={f.type || "text"} required={!f.optional} min={f.type === "number" ? 1 : undefined}
                  minLength={f.type === "password" ? 6 : undefined} value={form[f.k] ?? ""}
                  onChange={(e) => setField(f, e.target.value)} />
              )}
            </label>
          ))}
          <div className="row wide"><button className="primary">Save</button><button type="button" onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      ) : (
        <button className="primary" onClick={startNew}>Add {ent.label.toLowerCase().replace(/s$/, "")}</button>
      )}

      <div className="tablewrap">
        <table className="data">
          <thead><tr>{cols.map((f) => <th key={f.k}>{f.l}</th>)}<th /></tr></thead>
          <tbody>
            {rows.length === 0 && <tr><td colSpan={cols.length + 1} className="muted">Nothing here yet. Add the first entry above.</td></tr>}
            {rows.map((row) => (
              <tr key={row.id}>
                {cols.map((f) => <td key={f.k}>{show(row, f)}</td>)}
                <td className="actions">
                  {!ent.noEdit && <button onClick={() => startEdit(row)}>Edit</button>}
                  <button className="danger" onClick={() => remove(row)}>Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      </>}
    </>
  );
}
