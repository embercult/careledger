import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, mockServer } from "../test/server";
import { ME, renderApp } from "../test/render";

test("logs in and goes to next", async () => {
  const server = mockServer();
  server.on("GET /api/me", { detail: "login required" }, 401);
  server.on("POST /api/login", () => {
    server.on("GET /api/me", ME);
    return json(ME);
  });
  server.on("GET /api/review/next", null);
  const { router } = renderApp("/login?next=%2Freview");
  await userEvent.type(await screen.findByLabelText("Name"), "Viplav");
  await userEvent.type(screen.getByLabelText("Password"), "pw");
  await userEvent.click(screen.getByRole("button", { name: "Log in" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/review"));
  expect(server.calls.find((c) => c.path === "/api/login")?.body).toEqual({ name: "Viplav", password: "pw" });
});

test("shows wrong password", async () => {
  const server = mockServer();
  server.on("POST /api/login", { detail: "wrong" }, 401);
  renderApp("/login");
  await userEvent.type(await screen.findByLabelText("Name"), "Viplav");
  await userEvent.type(screen.getByLabelText("Password"), "nope");
  await userEvent.click(screen.getByRole("button", { name: "Log in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Wrong name or password");
});
