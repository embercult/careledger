import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, Outlet, useNavigate } from "@tanstack/react-router";
import { api } from "../api/client";
import { InfoIcon, ShieldCheckIcon } from "../icons";
import { meQuery } from "../router";

export function Shell() {
  const me = useQuery(meQuery);
  const patients = useQuery({ queryKey: ["patients"], queryFn: async () => (await api.GET("/api/patients")).data ?? [] });
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  async function logout() {
    await api.POST("/api/logout");
    queryClient.clear();
    await navigate({ to: "/login", search: { next: "/" } });
  }

  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar-inner">
          <span className="brand">
            <span className="brand-mark"><ShieldCheckIcon /></span>
            CareLedger
          </span>
          <nav aria-label="Main navigation">
            <Link to="/" activeOptions={{ exact: true }}>Inbox</Link>
            <Link to="/review">Review</Link>
            {patients.data?.map((p) => (
              <Link key={p.id} to="/patients/$patientId/timeline" params={{ patientId: String(p.id) }}>
                {p.display_name}
              </Link>
            ))}
          </nav>
          <div className="topbar-user">
            {me.data?.user.name && <span className="who">{me.data.user.name}</span>}
            <button type="button" className="link" onClick={() => void logout()}>Log out</button>
          </div>
        </div>
      </header>
      <p className="banner">
        <InfoIcon />
        <span>All values here are synthetic or public test data, never real family records.</span>
      </p>
      <main className="content"><Outlet /></main>
    </div>
  );
}
