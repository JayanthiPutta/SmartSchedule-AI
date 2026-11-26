import { Fragment } from "react";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

export const hue = (s) => [...(s || "x")].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);

/**
 * entries: flat list from /api/timetable. A cell can hold several entries when an elective runs
 * (one per option). secondary(e) is the small text line under the subject code.
 */
export default function TimetableGrid({ entries, settings, secondary, onSelect, selectedId }) {
  const { days_per_week: D, periods_per_day: P, break_after: B } = settings;
  const cell = {};
  entries.forEach((e) => {
    const k = `${e.day}-${e.period}`;
    (cell[k] = cell[k] || []).push(e);
  });

  const rows = [];
  for (let d = 0; d < D; d++) {
    const tds = [];
    for (let p = 0; p < P; p++) {
      if (B && p === B && d === 0) tds.push(<td key="lunch" className="lunch" rowSpan={D}><span>Lunch</span></td>);
      const items = cell[`${d}-${p}`];
      const first = items?.[0];
      const prev = cell[`${d}-${p - 1}`]?.[0];
      if (first?.block_id && prev?.block_id === first.block_id && !(B && p === B)) continue; // merged into previous cell
      let span = 1;
      if (first?.block_id) while (cell[`${d}-${p + span}`]?.[0]?.block_id === first.block_id) span++;

      let content = null;
      if (first && (first.is_elective || items.length > 1)) {
        content = (
          <div className="class elective" style={{ "--h": hue(first.group_name || first.subject_code) }}>
            <b>{first.group_name || "Elective"}</b>
            {items.map((e) => (
              <button key={e.id} className={`opt ${selectedId === e.id ? "picked" : ""}`} disabled={!onSelect}
                onClick={() => onSelect?.(e)} title={`${e.subject} · ${e.faculty} · ${e.room}`}>
                {e.subject_code}<span>{secondary(e)}</span>
              </button>
            ))}
          </div>
        );
      } else if (first) {
        content = (
          <button className={`class ${selectedId === first.id ? "picked" : ""}`} style={{ "--h": hue(first.subject_code) }}
            onClick={() => onSelect?.(first)} disabled={!onSelect}
            title={`${first.subject} · ${first.faculty} · ${first.section} · ${first.room}`}>
            <b>{first.subject_code}</b>
            <span>{secondary(first)}</span>
          </button>
        );
      }
      tds.push(<td key={p} colSpan={span} className={first ? "slot filled" : "slot"}>{content}</td>);
    }
    rows.push(<tr key={d}><th scope="row">{DAYS[d]}</th>{tds}</tr>);
  }
  return (
    <div className="grid-wrap">
      <table className="grid">
        <thead>
          <tr>
            <th />
            {Array.from({ length: P }, (_, p) => (
              <Fragment key={p}>
                {B && p === B ? <th className="lunch-h" /> : null}
                <th>Period {p + 1}</th>
              </Fragment>
            ))}
          </tr>
        </thead>
        <tbody>{rows}</tbody>
      </table>
    </div>
  );
}
