import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { api, type Brief, unwrap } from "../api/client";
import { PrinterIcon, ShieldCheckIcon } from "../icons";
import { briefRoute } from "../router";
import "./brief.css";

const cite = (v: Brief["lab_tests"][number]["values"][number]) =>
  `report ${v.document_id.slice(0, 8)}, page ${v.page_no}, checked by ${v.reviewed_by ?? "unknown"}`;

export function BriefPage() {
  const { patientId } = briefRoute.useParams();
  const id = Number(patientId);
  const brief = useQuery({
    queryKey: ["brief", id],
    queryFn: async () => unwrap(await api.GET("/api/patients/{patient_id}/brief", { params: { path: { patient_id: id } } })),
  });
  if (brief.isLoading) return <p className="muted">Loading…</p>;
  if (!brief.data) return <p className="error">Could not load the brief.</p>;
  const b = brief.data;
  return (
    <article className="brief">
      <header>
        <div className="brief-head">
          <div>
            <h1>Lab summary for {b.patient.display_name}</h1>
            <p className="brief-meta">Prepared {new Date().toLocaleDateString()} with CareLedger.</p>
          </div>
          <button type="button" className="no-print" onClick={() => window.print()}>
            <PrinterIcon />
            Print
          </button>
        </div>
        <p className="assurance">
          <ShieldCheckIcon />
          <span>Only values checked by a family member against the original report are listed.
            Each value names the report page it came from and who checked it.</span>
        </p>
      </header>
      {b.lab_tests.length === 0 ? (
        <p className="muted">No checked values yet.</p>
      ) : (
        <div className="brief-table-wrap">
          <table>
            <thead><tr><th>Test</th><th>Latest</th><th>Date</th><th>Earlier</th></tr></thead>
            <tbody>
              {b.lab_tests.map((a) => {
                const [latest, ...earlier] = a.values;
                return (
                  <tr key={a.label}>
                    <td>{a.label}
                      {a.unchecked_newer && (
                        <div className="unchecked">
                          <Link to="/review">Newer values not yet checked by a person</Link>
                        </div>
                      )}</td>
                    <td><strong>{latest?.value} {latest?.unit}</strong>
                      {latest?.flag && <span className="flag"> {latest.flag}</span>}
                      {latest?.range && <div className="muted">Range {latest.range}</div>}
                      {latest && <div className="cite">{cite(latest)}</div>}</td>
                    <td>{latest?.collection_date ?? "—"}</td>
                    <td>{earlier.slice(0, 3).map((v) => (
                      <div className="earlier-entry" key={v.value_id}>{v.value} {v.unit} <span className="muted">({v.collection_date ?? "date unknown"})</span>
                        <div className="cite">{cite(v)}</div></div>
                    ))}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <footer className="muted">Values are as printed on the lab reports. This summary is not medical advice.</footer>
    </article>
  );
}
