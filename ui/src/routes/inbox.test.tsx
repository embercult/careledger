import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, mockServer } from "../test/server";
import { ME, renderApp } from "../test/render";
import { inboxConfig } from "./inbox";

const doc = (over: Record<string, unknown> = {}) => ({
  id: "d1", status: "done", source: "synthetic", reject_reason: null, repeat_of: null,
  received_at: "2026-12-17T10:00:00+00:00", uploaded_by: "Viplav", ...over,
});

function setup(documents: unknown[] = []) {
  const server = mockServer();
  server.on("GET /api/me", ME);
  server.on("GET /api/patients", []);
  server.on("GET /api/documents", documents);
  return server;
}

const file = (name: string, type: string) => new File(["%PDF-1.7 test"], name, { type });

test("uploads and lists the document", async () => {
  const server = setup();
  server.on("POST /api/documents", () => {
    server.on("GET /api/documents", [doc({ status: "received" })]);
    return json({ document_id: "d1", status: "received", repeat_of: null, reason: null }, 201);
  });
  renderApp("/");
  await userEvent.upload(await screen.findByLabelText(/choose a report/i), file("r.pdf", "application/pdf"));
  expect(await screen.findByText(/uploaded r\.pdf/i)).toBeInTheDocument();
  const row = await screen.findByRole("row", { name: /synthetic/i });
  expect(within(row).getByText(/waiting to be read/i)).toBeInTheDocument();
});

test("rejected upload shows the reason", async () => {
  const server = setup([doc()]);
  server.on("POST /api/documents", () => json({ document_id: "d2", status: "rejected", repeat_of: null,
    reason: "pii_not_checked" }, 422));
  renderApp("/");
  await userEvent.upload(await screen.findByLabelText(/choose a report/i), file("eka.png", "image/png"));
  expect(await screen.findByRole("alert")).toHaveTextContent(/has not been checked for personal details/i);
});

test.each([400, 413])("too large is refused (%i)", async (status) => {
  const server = setup();
  server.on("POST /api/documents", { reason: "too_large" }, status);
  renderApp("/");
  await userEvent.upload(await screen.findByLabelText(/choose a report/i), file("big.pdf", "application/pdf"));
  expect(await screen.findByRole("alert")).toHaveTextContent(/larger than 20 MB/i);
});

test("duplicate upload says so", async () => {
  const server = setup();
  server.on("POST /api/documents", { document_id: "d3", status: "received", repeat_of: "d1", reason: null }, 201);
  renderApp("/");
  await userEvent.upload(await screen.findByLabelText(/choose a report/i), file("r.pdf", "application/pdf"));
  expect(await screen.findByText(/already uploaded/i)).toBeInTheDocument();
});

test("polls while processing and stops when done", async () => {
  inboxConfig.pollMs = 50;
  const server = setup([doc({ status: "processing" })]);
  renderApp("/");
  expect(await screen.findByText(/being read/i)).toBeInTheDocument();
  server.on("GET /api/documents", [doc({ status: "done" })]);
  expect(await screen.findByText(/ready to review/i)).toBeInTheDocument();
  const before = server.calls.filter((c) => c.path === "/api/documents").length;
  await new Promise((r) => setTimeout(r, 300));
  await waitFor(() => expect(server.calls.filter((c) => c.path === "/api/documents").length).toBe(before));
});

test("a file whose report was already received says its values are not repeated", async () => {
  setup([doc({ reports_note: "same report as an earlier upload; its values are not repeated" })]);
  renderApp("/");
  expect(await screen.findByText(/same report as an earlier upload/i)).toBeInTheDocument();
});

test("a file sent on WhatsApp says so and names the family member, not the number", async () => {
  setup([doc({ channel: "whatsapp", sent_by: "Mum", uploaded_by: null })]);
  renderApp("/");
  expect(await screen.findByText("WhatsApp · Mum")).toBeInTheDocument();
});

test("a document waiting for model quota says when it resumes", async () => {
  setup([doc({ status: "processing", waiting_until: "2026-12-19T08:05:00+00:00" })]);
  renderApp("/");
  const row = await screen.findByRole("row", { name: /synthetic/i });
  const when = new Date("2026-12-19T08:05:00+00:00").toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  expect(within(row).getByText(new RegExp(`waiting for model quota, resumes .*${when}`, "i"))).toBeInTheDocument();
});

test("a repeated file is not polled and says it is not read again", async () => {
  inboxConfig.pollMs = 50;
  const server = setup([doc({ id: "d2", status: "received", repeat_of: "d1" })]);
  renderApp("/");
  const row = await screen.findByRole("row", { name: /synthetic/i });
  expect(within(row).getByText(/same file as earlier, not read again/i)).toBeInTheDocument();
  await new Promise((r) => setTimeout(r, 200));
  expect(server.calls.filter((c) => c.path === "/api/documents").length).toBe(1);
});
