import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { mockServer } from "../test/server";
import { ME, renderApp } from "../test/render";

const BRIEF = {
  patient: { id: 1, display_name: "Sushila Devi" },
  note: "Only human-verified values are included.",
  lab_tests: [
    { lab_test_key: "hba1c", label: "HbA1c", values: [
      { value_id: "a", value: "6.4", unit: "%", collection_date: "2026-04-02", document_id: "0f3c9a2e-1111", page_no: 1, reviewed_by: "Viplav" },
      { value_id: "b", value: "6.1", unit: "%", collection_date: "2026-01-10", document_id: "9a77b001-2222", page_no: 2, reviewed_by: "Sibling" }] },
    { lab_test_key: "urea", label: "Urea", values: [
      { value_id: "c", value: "32", unit: "mg/dL", collection_date: "2026-04-02", document_id: "0f3c9a2e-1111", page_no: 1, reviewed_by: "Viplav" }] },
  ],
};

function setup() {
  const server = mockServer();
  server.on("GET /api/me", ME);
  server.on("GET /api/patients", [{ id: 1, display_name: "Sushila Devi", sex: "F", birth_year: 1958 }]);
  server.on("GET /api/patients/1/brief", BRIEF);
}

test("brief shows exactly the server's verified list and says so", async () => {
  setup();
  renderApp("/patients/1/brief");
  expect(await screen.findByRole("heading", { name: /Sushila Devi/ })).toBeInTheDocument();
  expect(screen.getByText(/only values checked by a family member against the original report/i)).toBeInTheDocument();
  const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
  expect(rows.map((r) => within(r).getAllByRole("cell")[0]!.textContent)).toEqual(["HbA1c", "Urea"]);
  expect(rows[0]).toHaveTextContent("6.4");
  expect(rows[0]).toHaveTextContent("6.1");
});

test("each value cites page and caregiver", async () => {
  setup();
  renderApp("/patients/1/brief");
  expect(await screen.findAllByText(/report 0f3c9a2e, page 1, checked by Viplav/i)).toHaveLength(2);  // HbA1c and Urea
  expect(screen.getByText(/report 9a77b001, page 2, checked by Sibling/i)).toBeInTheDocument();
});

test("print button calls window.print", async () => {
  setup();
  const print = vi.spyOn(window, "print").mockImplementation(() => {});
  renderApp("/patients/1/brief");
  await userEvent.click(await screen.findByRole("button", { name: /print/i }));
  expect(print).toHaveBeenCalled();
});

test("a test with a newer unchecked value says so, and values show their range and flag", async () => {
  const server = mockServer();
  server.on("GET /api/me", ME);
  server.on("GET /api/patients", []);
  server.on("GET /api/patients/1/brief", { ...BRIEF, lab_tests: [{ ...BRIEF.lab_tests[0], unchecked_newer: true,
    values: [{ ...BRIEF.lab_tests[0]!.values[0], range: "6.0-24.0", flag: "H" }] }] });
  renderApp("/patients/1/brief");
  expect(await screen.findByText(/newer values not yet checked by a person/i)).toBeInTheDocument();
  expect(screen.getByText(/6\.0-24\.0/)).toBeInTheDocument();
  expect(screen.getByText(/\bH\b/)).toBeInTheDocument();
});
