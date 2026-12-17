import { useMemo } from "react";
import type { Patient } from "../api/client";
import { useShortcuts } from "./useShortcuts";

export function PatientPicker({ patients, busy, onPick }: { patients: Patient[]; busy: boolean; onPick: (id: number) => void }) {
  const keys = useMemo(() => Object.fromEntries(patients.slice(0, 9).map((p, i) => [String(i + 1), () => onPick(p.id)])),
    [patients, onPick]);
  useShortcuts(keys, !busy);
  return (
    <section className="fact-panel">
      <h2>Whose report is this?</h2>
      <p className="muted">Choose the parent this report belongs to.</p>
      <div className="actions">
        {patients.map((p, i) => (
          <button key={p.id} disabled={busy} onClick={() => onPick(p.id)}>{p.display_name} <kbd>{i + 1}</kbd></button>
        ))}
      </div>
    </section>
  );
}
