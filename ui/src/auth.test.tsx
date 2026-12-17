import { screen, waitFor } from "@testing-library/react";
import { json, mockServer } from "./test/server";
import { ME, renderApp } from "./test/render";

test("anonymous visit goes to login with next", async () => {
  const server = mockServer();
  server.on("GET /api/me", { detail: "login required" }, 401);
  const { router } = renderApp("/review");
  await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
  expect(router.state.location.search).toEqual({ next: "/review" });
});

test("401 redirects to login and back", async () => {
  const server = mockServer();
  server.on("GET /api/me", ME);
  server.on("GET /api/review/next", () => json({ detail: "login required" }, 401));  // session expired
  const { router } = renderApp("/review");
  await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
  expect(router.state.location.search).toEqual({ next: "/review" });
  expect(await screen.findByLabelText("Name")).toBeInTheDocument();
});

test("shell shows the user and the test-data banner", async () => {
  const server = mockServer();
  server.on("GET /api/me", ME);
  server.on("GET /api/documents", []);
  renderApp("/");
  expect(await screen.findByText("Viplav")).toBeInTheDocument();
  expect(screen.getByText(/synthetic or public test data/i)).toBeInTheDocument();
});
