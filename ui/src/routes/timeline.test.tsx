import { screen, within } from "@testing-library/react";
import { mockServer } from "../test/server";
import { ME, renderApp } from "../test/render";

const PATIENTS = [{ id: 2, display_name: "Ramesh Kumar", sex: "M", birth_year: 1954 }];
const point = (over: Record<string, unknown>) => ({ value_id: "f", lab_test_key: null, label: "HbA1c", value: "6.1", unit: "%",
  collection_date: "2026-01-10", status: "verified", human_verified: true, ...over });

function setup(points: unknown[]) {
  const server = mockServer();
  server.on("GET /api/me", ME);
  server.on("GET /api/patients", PATIENTS);
  server.on("GET /api/patients/2/timeline", points);
}

test("groups points by labTest", async () => {
  setup([point({ value_id: "a" }), point({ value_id: "b", collection_date: "2026-04-02", value: "6.4" }),
         point({ value_id: "c", label: "Glucose Fasting", value: "112", unit: "mg/dL" })]);
  renderApp("/patients/2/timeline");
  expect(await screen.findByRole("heading", { name: "HbA1c" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Glucose Fasting" })).toBeInTheDocument();
  const hba1c = screen.getByRole("table", { name: "HbA1c values" });
  expect(within(hba1c).getAllByRole("row")).toHaveLength(3);  // header + 2 values, newest first
  expect(within(hba1c).getAllByRole("row")[1]).toHaveTextContent("6.4");
});

test("timeline labels unreviewed points", async () => {
  setup([point({ value_id: "a" }), point({ value_id: "b", value: "7.0", collection_date: "2026-05-01",
                                          status: "auto_checked", human_verified: false })]);
  renderApp("/patients/2/timeline");
  const row = await screen.findByRole("row", { name: /7\.0/ });
  expect(row).toHaveClass("unreviewed");
  expect(within(row).getByText(/auto-checked, not yet reviewed/i)).toBeInTheDocument();
  expect(within(screen.getByRole("row", { name: /6\.1/ })).getByText(/checked by a family member/i)).toBeInTheDocument();
  const chart = document.querySelector(".lab-test svg")!;
  expect(chart.querySelectorAll("circle.point-unreviewed")).toHaveLength(1);
  expect(chart.querySelectorAll("circle.point-reviewed")).toHaveLength(1);
});

test("empty timeline explains why", async () => {
  setup([]);
  renderApp("/patients/2/timeline");
  expect(await screen.findByText(/no reviewed values yet/i)).toBeInTheDocument();
});
