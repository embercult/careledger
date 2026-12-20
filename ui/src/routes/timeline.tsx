import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { CartesianGrid, Line, LineChart, Tooltip, XAxis, YAxis } from "recharts";
import { api, type TimelinePoint, unwrap } from "../api/client";
import { timelineRoute } from "../router";
import "./timeline.css";

const UNREVIEWED = "auto-checked, not yet reviewed";
const REVIEWED = "checked by a family member";

/** One series per labTest (LOINC) when known, so 'Urea' and 'Blood Urea' are one line; else per printed name. */
function byLabel(points: TimelinePoint[]): [string, TimelinePoint[]][] {
  const groups = new Map<string, TimelinePoint[]>();
  for (const p of points) {
    const key = p.lab_test_key ?? `label:${p.label}`;
    groups.set(key, [...(groups.get(key) ?? []), p]);
  }
  return [...groups.values()].map((pts): [string, TimelinePoint[]] => [pts[0]!.label, pts])
    .sort(([a], [b]) => a.localeCompare(b));
}

const num = (v: string) => Number.parseFloat(v.replace(/,/g, ""));

const TOOLTIP_CONTENT = {
  backgroundColor: "#ffffff",
  border: "1px solid #c4d1dc",
  borderRadius: 8,
  boxShadow: "0 4px 12px rgba(15, 23, 42, 0.08)",
  fontSize: "0.85rem",
};

const TOOLTIP_LABEL = {
  color: "#0f172a",
  fontWeight: 600,
  marginBottom: 2,
};

export function TimelinePage() {
  const { patientId } = timelineRoute.useParams();
  const id = Number(patientId);
  const patients = useQuery({ queryKey: ["patients"], queryFn: async () => unwrap(await api.GET("/api/patients")) });
  const points = useQuery({
    queryKey: ["timeline", id],
    queryFn: async () => unwrap(await api.GET("/api/patients/{patient_id}/timeline", { params: { path: { patient_id: id } } })),
  });
  const name = patients.data?.find((p) => p.id === id)?.display_name ?? "";

  return (
    <section className="timeline">
      <header className="timeline-head">
        <h1>{name} — timeline</h1>
        <Link className="cta-link" to="/patients/$patientId/brief" params={{ patientId }}>Doctor brief →</Link>
      </header>
      <p className="legend">
        <span className="dot reviewed" /> {REVIEWED} <span className="dot unreviewed" /> {UNREVIEWED}
      </p>
      {points.isLoading && <p className="muted">Loading…</p>}
      {points.data?.length === 0 && <p className="muted">No values yet. Values appear here once they are verified in Review, or auto-checked.</p>}
      <div className="lab-tests">
        {byLabel(points.data ?? []).map(([label, pts]) => <LabTestCard key={label} label={label} points={pts} />)}
      </div>
    </section>
  );
}

function LabTestCard({ label, points }: { label: string; points: TimelinePoint[] }) {
  const dated = points.filter((p) => p.collection_date && Number.isFinite(num(p.value)))
    .sort((a, b) => a.collection_date!.localeCompare(b.collection_date!))
    .map((p) => ({ date: p.collection_date!, value: num(p.value), reviewed: p.human_verified }));
  const newestFirst = [...points].sort((a, b) => (b.collection_date ?? "").localeCompare(a.collection_date ?? ""));
  return (
    <article className="lab-test">
      <h2>{label}</h2>
      {dated.length >= 2 && (
        <div className="chart-wrap">
          <LineChart width={360} height={148} data={dated} margin={{ top: 10, right: 14, bottom: 2, left: -12 }}>
            <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#4b5c70" }} tickLine={false} axisLine={{ stroke: "#dce4ea" }} />
            <YAxis tick={{ fontSize: 11, fill: "#4b5c70" }} tickLine={false} axisLine={false} domain={["auto", "auto"]} />
            <Tooltip contentStyle={TOOLTIP_CONTENT} labelStyle={TOOLTIP_LABEL} />
            <Line type="monotone" dataKey="value" stroke="#0f6b6e" strokeWidth={2.25} isAnimationActive={false}
                  activeDot={{ r: 5.5, stroke: "#0f6b6e", strokeWidth: 2, fill: "#ffffff" }}
                  dot={(props: { cx?: number; cy?: number; index?: number }) => {
                    const reviewed = dated[props.index ?? 0]?.reviewed;
                    return <circle key={props.index} cx={props.cx} cy={props.cy} r={4.5}
                                   className={reviewed ? "point-reviewed" : "point-unreviewed"} />;
                  }} />
          </LineChart>
        </div>
      )}
      <table aria-label={`${label} values`}>
        <thead><tr><th>Date</th><th>Value</th><th>Status</th></tr></thead>
        <tbody>
          {newestFirst.map((p) => (
            <tr key={p.value_id} className={p.human_verified ? "reviewed" : "unreviewed"}>
              <td>{p.collection_date ?? "date unknown"}</td>
              <td>{p.value} {p.unit}</td>
              <td>{p.human_verified ? REVIEWED : UNREVIEWED}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </article>
  );
}
