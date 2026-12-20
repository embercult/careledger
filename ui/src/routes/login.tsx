import { useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { api } from "../api/client";
import { ShieldCheckIcon } from "../icons";

export function LoginPage() {
  const { next } = useSearch({ from: "/login" });
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    const res = await api.POST("/api/login", {
      body: { name: String(form.get("name") ?? ""), password: String(form.get("password") ?? "") },
    });
    setBusy(false);
    if (!res.response.ok) {
      setError(res.response.status === 401 ? "Wrong name or password." : "Could not log in. Is the server running?");
      return;
    }
    queryClient.setQueryData(["me"], res.data);
    await navigate({ to: next.startsWith("/") && !next.startsWith("//") ? next : "/" });
  }

  return (
    <main className="login">
      <div className="login-brand"><ShieldCheckIcon /></div>
      <h1>CareLedger</h1>
      <p className="muted">Your parents' lab reports, checked against the original page.</p>
      <form onSubmit={submit}>
        <label>Name<input name="name" autoComplete="username" required autoFocus /></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
        {error && <p role="alert" className="error">{error}</p>}
        <button className="primary" type="submit" disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
      </form>
    </main>
  );
}
