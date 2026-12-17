import { useEffect } from "react";

const FIELD = "input, textarea, select, [contenteditable='true']";
const CONTROL = "button, a, [role='button'], [role='link'], summary";

/** Single-key shortcuts on the window.
 *  - Never while typing in a field, except keys listed in `fieldKeys` (e.g. Escape to leave a form).
 *  - Never when a button or link has focus: Enter/Space there must activate that control, not the shortcut
 *    (otherwise Enter on "Reject" would record a verification).
 *  - Never on key repeat: holding Enter must not approve value after value unseen. */
export function useShortcuts(keys: Record<string, () => void>, enabled = true, fieldKeys: string[] = []): void {
  useEffect(() => {
    if (!enabled) return;
    function onKey(e: KeyboardEvent) {
      if (e.repeat || e.ctrlKey || e.metaKey || e.altKey) return;
      const t = e.target instanceof Element ? e.target : null;
      if (t?.closest(FIELD) && !fieldKeys.includes(e.key)) return;
      if (t?.closest(CONTROL) && (e.key === "Enter" || e.key === " ")) return;
      const handler = keys[e.key] ?? keys[e.key.toLowerCase()];
      if (handler) {
        e.preventDefault();
        handler();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [keys, enabled, fieldKeys]);
}
