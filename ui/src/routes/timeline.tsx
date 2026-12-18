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
        <Link to="/patients/$patientId/brief" params={{ patientId }}>Doctor brief →</Link>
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
        <LineChart width={360} height={140} data={dated} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
          <CartesianGrid stroke="#e6e9ef" vertical={false} />
          <XAxis dataKey="date" tick={{ fontSize: 11 }} />
          <YAxis tick={{ fontSize: 11 }} domain={["auto", "auto"]} />
          <Tooltip />
          <Line type="monotone" dataKey="value" stroke="#2357c6" isAnimationActive={false}
                dot={(props: { cx?: number; cy?: number; index?: number }) => {
                  const reviewed = dated[props.index ?? 0]?.reviewed;
                  return <circle key={props.index} cx={props.cx} cy={props.cy} r={4}
                                 className={reviewed ? "point-reviewed" : "point-unreviewed"} />;
                }} />
        </LineChart>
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
