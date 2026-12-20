import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { valueItem } from "../review/fixtures";
import { json, mockServer } from "../test/server";
import { ME, renderApp } from "../test/render";

const PATIENTS = [{ id: 1, display_name: "Sushila Devi", sex: "F", birth_year: 1958 },
                  { id: 2, display_name: "Ramesh Kumar", sex: "M", birth_year: 1954 }];

function setup(first: unknown) {
  const server = mockServer();
  server.on("GET /api/me", ME);
  server.on("GET /api/patients", PATIENTS);
  server.on("GET /api/review/next", first);
  return server;
}

/** Enter is ignored for 300 ms after a value appears, so a caregiver sees it before accepting it. */
const settle = () => new Promise((r) => setTimeout(r, 350));

const posted = (server: ReturnType<typeof setup>, suffix: string) =>
  server.calls.filter((c) => c.method === "POST" && c.path.endsWith(suffix));

test("enter verifies and loads the next item", async () => {
  const server = setup(valueItem());
  server.on("POST /api/values/f1/verify", () => {
    server.on("GET /api/review/next", valueItem({ id: "f2", label_text: "Urea", value_raw: "32" }));
    return json({ value_id: "f1", status: "verified", corrected: false });
  });
  renderApp("/review");
  expect(await screen.findByText("12.4")).toBeInTheDocument();
  await settle();
  await userEvent.keyboard("{Enter}");
  expect(await screen.findByText("Urea")).toBeInTheDocument();
  expect(posted(server, "/verify")[0]!.body).toEqual({ version: 1 });
  expect(screen.getByRole("status")).toHaveTextContent(/verified/i);
});

test("edit then enter saves a correction", async () => {
  const server = setup(valueItem());
  server.on("POST /api/values/f1/verify", { value_id: "f9", status: "verified", corrected: true });
  renderApp("/review");
  await screen.findByText("12.4");
  await userEvent.keyboard("e");
  const input = await screen.findByLabelText("Value");
  await userEvent.clear(input);
  await userEvent.type(input, "12.9{Enter}");
  await waitFor(() => expect(posted(server, "/verify")[0]!.body).toEqual({ version: 1, value: "12.9" }));  // unit unchanged: not sent
});

test("reject requires a reason", async () => {
  const server = setup(valueItem());
  server.on("POST /api/values/f1/reject", { value_id: "f1", status: "rejected" });
  renderApp("/review");
  await screen.findByText("12.4");
  await userEvent.keyboard("r");
  const confirm = await screen.findByRole("button", { name: "Reject" });
  expect(confirm).toBeDisabled();
  await userEvent.click(screen.getByLabelText("Duplicate row"));
  await userEvent.click(confirm);
  await waitFor(() => expect(posted(server, "/reject")[0]!.body).toEqual({ version: 1, reason: "duplicate_row" }));
});

test("review shows conflict and reloads", async () => {
  const server = setup(valueItem());
  server.on("POST /api/values/f1/verify", () => {
    server.on("GET /api/review/next", valueItem({ id: "f2", label_text: "Creatinine", value_raw: "0.9" }));
    return json({ detail: "changed" }, 409);
  });
  renderApp("/review");
  await screen.findByText("12.4");
  await settle();
  await userEvent.keyboard("{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent(/someone else changed this value/i);
  expect(await screen.findByText("Creatinine")).toBeInTheDocument();
});

test("ungrounded badge explains the reason", async () => {
  setup(valueItem({ gates: { grounded: { result: "fail", reasons: ["not_same_row"] },
                            unit_matches_evidence: { result: "fail" } }, unit_raw: "gm/dl", unit_text: "gm/md" }, "ungrounded"));
  renderApp("/review");
  expect(await screen.findByText(/could not confirm this value on the page/i)).toBeInTheDocument();
  expect(screen.getByText(/not on the same row as the test name/i)).toBeInTheDocument();
  expect(screen.getByText(/model read the unit as “gm\/dl”; the page text says “gm\/md”/i)).toBeInTheDocument();
});

test("on a photo, a garbled OCR unit is evidence and the model's unit is shown", async () => {
  setup(valueItem({ gates: { grounded: { result: "pass" }, image_page: true,
                            unit_matches_evidence: { result: "fail", page_text: "7p/6" } }, unit_raw: "g/dL", unit_text: null }));
  renderApp("/review");
  expect(await screen.findByText(/model read the unit as “g\/dL”; the page text \(OCR\) reads “7p\/6”/i)).toBeInTheDocument();
});

test("a disputed photo unit needs an explicit choice: Enter does not verify", async () => {
  const server = setup(valueItem({ gates: { grounded: { result: "pass" }, image_page: true,
                                           unit_matches_evidence: { result: "fail", page_text: "mmol/L" } },
                                  unit_raw: "mg/dL", unit_text: null }));
  server.on("POST /api/values/f1/verify", { value_id: "f9", status: "verified", corrected: true });
  renderApp("/review");
  await screen.findByText("12.4");
  await settle();
  await userEvent.keyboard("{Enter}");
  expect(posted(server, "/verify")).toHaveLength(0);
  expect(screen.queryByRole("button", { name: /matches the page/i })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /unit is “mmol\/L”/i }));
  await waitFor(() => expect(posted(server, "/verify")[0]!.body).toEqual({ version: 1, unit: "mmol/L" }));
});

test("same-report question: Y merges, Enter does nothing", async () => {
  const page = (id: number) => ({ page_id: id, page_image_url: `/api/pages/${id}/image`, page_width_px: 1000, page_height_px: 1400 });
  const server = setup({ item_id: 7, kind: "grouping", reason: "same_report: test", report_id: "r2", report_value: null,
                         page: page(2), other_report_id: "r1", other_page: page(1) });
  server.on("POST /api/review/7/grouping", () => {
    server.on("GET /api/review/next", null);
    return json({ item_id: 7, merged: true });
  });
  renderApp("/review");
  expect(await screen.findByText(/same report\?/i)).toBeInTheDocument();
  await settle();
  await userEvent.keyboard("{Enter}");
  expect(posted(server, "/grouping")).toHaveLength(0);
  await userEvent.keyboard("y");
  await waitFor(() => expect(posted(server, "/grouping")[0]!.body).toEqual({ same: true }));
});

test("an amended value says what it changed from", async () => {
  setup(valueItem({ gates: { grounded: { result: "pass" },
                            grouping_certain: { result: "fail", detail: "changed from 6.1 in the report of 12/08/2026 it amends" } } }));
  renderApp("/review");
  expect(await screen.findByText(/changed from 6\.1 in the report of 12\/08\/2026/i)).toBeInTheDocument();
});

test("patient item assigns with key 1", async () => {
  const server = setup({ item_id: 5, kind: "patient", reason: "choose_patient", report_id: "r1", report_value: null, page: null });
  server.on("POST /api/reports/r1/patient", () => {
    server.on("GET /api/review/next", null);
    return json({ report_id: "r1", patient_id: 1 });
  });
  renderApp("/review");
  expect(await screen.findByText(/whose report is this/i)).toBeInTheDocument();
  await userEvent.keyboard("1");
  await waitFor(() => expect(posted(server, "/patient")[0]!.body).toEqual({ patient_id: 1 }));
  expect(await screen.findByText(/nothing to review/i)).toBeInTheDocument();
});

test("page item can be dismissed", async () => {
  const server = setup({ item_id: 9, kind: "unreadable_page", reason: "page_unreadable_by_model", report_id: "r1", report_value: null,
    page: { page_id: 7, page_image_url: "/api/pages/7/image", page_width_px: 2000, page_height_px: 2828 } });
  server.on("POST /api/review/9/dismiss", { item_id: 9, status: "dismissed" });
  renderApp("/review");
  expect(await screen.findByText(/could not read this page/i)).toBeInTheDocument();
  await userEvent.click(screen.getByLabelText("Not a page of test results"));
  await userEvent.click(screen.getByRole("button", { name: "Close this page" }));
  await waitFor(() => expect(posted(server, "/dismiss")[0]!.body).toEqual({ reason: "page_not_a_lab_table" }));
});

test("enter on a focused button does not verify", async () => {
  const server = setup(valueItem());
  server.on("POST /api/values/f1/verify", { value_id: "f1", status: "verified", corrected: false });
  renderApp("/review");
  await screen.findByText("12.4");
  await settle();
  screen.getByRole("button", { name: /^reject/i }).focus();
  await userEvent.keyboard("{Enter}");
  expect(await screen.findByRole("button", { name: "Reject" })).toBeInTheDocument();  // the reject dialog opened
  expect(posted(server, "/verify")).toHaveLength(0);
  screen.getByRole("link", { name: "Inbox" }).focus();
  await userEvent.keyboard("{Escape}");
  expect(posted(server, "/verify")).toHaveLength(0);
});

test("enter right after a value appears is ignored", async () => {
  const server = setup(valueItem());
  renderApp("/review");
  await screen.findByText("12.4");
  await userEvent.keyboard("{Enter}");
  expect(posted(server, "/verify")).toHaveLength(0);
});

test("a held-down Enter verifies one value, not a run of them", async () => {
  const server = setup(valueItem());
  let n = 0;
  server.on("POST /api/values/f1/verify", () => {
    n += 1;
    server.on("GET /api/review/next", valueItem({ id: `f${n + 1}`, label_text: `Test${n}` }));
    return json({ value_id: "f1", status: "verified", corrected: false });
  });
  renderApp("/review");
  await screen.findByText("12.4");
  await settle();
  await userEvent.keyboard("{Enter>5}");  // keydown x5 with repeat, then keyup
  await screen.findByText("Test1");
  await new Promise((r) => setTimeout(r, 400));
  expect(server.calls.filter((c) => c.method === "POST")).toHaveLength(1);
});

test("a failed queue load is an error, not an all-clear", async () => {
  setup({ detail: "boom" });
  const server = mockServer();
  server.on("GET /api/me", ME);
  server.on("GET /api/patients", PATIENTS);
  server.on("GET /api/review/next", { detail: "boom" }, 500);
  renderApp("/review");
  expect(await screen.findByRole("alert")).toHaveTextContent(/could not load the review queue/i);
  expect(screen.queryByText(/nothing to review/i)).not.toBeInTheDocument();
});

test("saving an unchanged edit is a plain verify", async () => {
  const server = setup(valueItem({ unit_raw: null, unit_text: null }));
  server.on("POST /api/values/f1/verify", { value_id: "f1", status: "verified", corrected: false });
  renderApp("/review");
  await screen.findByText("12.4");
  await userEvent.keyboard("e");
  await userEvent.type(await screen.findByLabelText("Value"), "{Enter}");
  await waitFor(() => expect(posted(server, "/verify")[0]!.body).toEqual({ version: 1 }));
});

test("only the changed field is sent as a correction", async () => {
  const server = setup(valueItem());
  server.on("POST /api/values/f1/verify", { value_id: "f9", status: "verified", corrected: true });
  renderApp("/review");
  await screen.findByText("12.4");
  await userEvent.keyboard("e");
  const unit = await screen.findByLabelText("Unit");
  await userEvent.clear(unit);
  await userEvent.type(unit, "gm/dL{Enter}");
  await waitFor(() => expect(posted(server, "/verify")[0]!.body).toEqual({ version: 1, unit: "gm/dL" }));
});

test("an empty value cannot be saved", async () => {
  const server = setup(valueItem());
  renderApp("/review");
  await screen.findByText("12.4");
  await userEvent.keyboard("e");
  const input = await screen.findByLabelText("Value");
  await userEvent.clear(input);
  await userEvent.type(input, "   {Enter}");
  expect(await screen.findByText(/enter the value as printed/i)).toBeInTheDocument();
  expect(posted(server, "/verify")).toHaveLength(0);
});

test("escape leaves edit mode from inside the field", async () => {
  setup(valueItem());
  renderApp("/review");
  await screen.findByText("12.4");
  await userEvent.keyboard("e");
  await screen.findByLabelText("Value");
  await userEvent.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByLabelText("Value")).not.toBeInTheDocument());
});

test("reject focuses the reasons and forgets a cancelled choice", async () => {
  setup(valueItem());
  renderApp("/review");
  await screen.findByText("12.4");
  await userEvent.keyboard("r");
  await waitFor(() => expect(screen.getByLabelText("Not a test result")).toHaveFocus());
  await userEvent.click(screen.getByLabelText("Duplicate row"));
  await userEvent.keyboard("{Escape}");
  await userEvent.keyboard("r");
  expect(await screen.findByRole("button", { name: "Reject" })).toBeDisabled();
});

test("the patient question shows the report's first page", async () => {
  setup({ item_id: 5, kind: "patient", reason: "choose_patient", report_id: "r1", report_value: null,
          page: { page_id: 7, page_image_url: "/api/pages/7/image", page_width_px: 2000, page_height_px: 2828 } });
  renderApp("/review");
  expect(await screen.findByText(/whose report is this/i)).toBeInTheDocument();
  expect(screen.getByAltText("Original report page")).toHaveAttribute("src", "/api/pages/7/image");
});

test("reportValue panel lists why the value needs review", async () => {
  setup(valueItem({ gates: { grounded: { result: "pass", reasons: [] }, layout_trusted: { result: "fail", detail: "" },
                            patient_resolved: { result: "fail" }, table_read_agrees: { result: "pass" },
                            always_review: { abnormal: true, image_page: false } } }));
  renderApp("/review");
  const why = await screen.findByRole("list", { name: /why this needs your review/i });
  expect(why).toHaveTextContent(/this lab's layout is not yet trusted/i);
  expect(why).toHaveTextContent(/the parent has not been chosen/i);
  expect(why).toHaveTextContent(/outside the printed range/i);
  expect(why).not.toHaveTextContent(/second read/i);
});

test("an amended value can be verified while keeping the earlier one", async () => {
  const server = setup(valueItem({ gates: { grouping_certain: { result: "fail",
    detail: "changed from 5.4 in the report of 12/08/2026 it amends; verifying replaces 5.4 (keep both if it is a separate test)" } } }));
  server.on("POST /api/values/f1/verify", { value_id: "f1", status: "verified", corrected: false });
  renderApp("/review");
  await userEvent.click(await screen.findByRole("button", { name: /keep both/i }));
  await waitFor(() => expect(posted(server, "/verify")[0]!.body).toEqual({ version: 1, keep_previous: true }));
});

test("an implausible correction asks the caregiver to confirm it", async () => {
  const server = setup(valueItem());
  let calls = 0;
  server.on("POST /api/values/f1/verify", () => {
    calls += 1;
    return calls === 1
      ? json({ detail: "1240.0 g/dL is outside 2.0–25.0: probably a misread: confirm the correction if the page really says so" }, 422)
      : json({ value_id: "f9", status: "verified", corrected: true });
  });
  renderApp("/review");
  await screen.findByText("12.4");
  await userEvent.keyboard("e");
  const input = await screen.findByLabelText("Value");
  await userEvent.clear(input);
  await userEvent.type(input, "1240{Enter}");
  await userEvent.click(await screen.findByRole("button", { name: /the page says 1240/i }));
  await waitFor(() => expect(posted(server, "/verify")[1]!.body).toEqual({ version: 1, value: "1240", confirm: true }));
});

test("the patient question can answer not one of ours", async () => {
  const server = setup({ item_id: 5, kind: "patient", reason: "choose_patient", report_id: "r1", report_value: null, page: null });
  server.on("POST /api/reports/r1/not-ours", { report_id: "r1", rejected: 8 });
  renderApp("/review");
  await userEvent.click(await screen.findByRole("button", { name: /not one of ours/i }));
  await waitFor(() => expect(posted(server, "/not-ours")).toHaveLength(1));
});

test("a test printed twice on the page says so", async () => {
  setup(valueItem({ printed_times: 2 }));
  renderApp("/review");
  expect(await screen.findByText(/printed 2 times on this page/i)).toBeInTheDocument();
});

test("review panel explains pixel, unit and regrouped review reasons", async () => {
  setup(valueItem({ gates: { grounded: { result: "pass" }, pixels_agree: { result: "fail" },
                            unit_matches_evidence: { result: "fail" }, always_review: { regrouped: true } } }));
  renderApp("/review");
  const why = await screen.findByRole("list", { name: /why this needs your review/i });
  expect(why).toHaveTextContent(/pixel read of the page did not match/i);
  expect(why).toHaveTextContent(/disagree on the unit/i);
  expect(why).toHaveTextContent(/reopened, unlinked, or moved/i);
});

test("value with no highlighted spot cannot be verified", async () => {
  const server = setup(valueItem({ bbox: null, has_highlight: false }));
  renderApp("/review");
  expect(await screen.findByText(/no highlighted spot on the page/i)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /matches the page/i })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /^edit/i })).not.toBeInTheDocument();
  await settle();
  await userEvent.keyboard("{Enter}");
  expect(posted(server, "/verify")).toHaveLength(0);
});

test("undated report asks for collection date before verifying", async () => {
  const server = setup(valueItem({ collection_date: null, needs_collection_date: true }));
  server.on("POST /api/values/f1/verify", { value_id: "f1", status: "verified", corrected: false });
  renderApp("/review");
  const btn = await screen.findByRole("button", { name: /matches the page/i });
  expect(btn).toBeDisabled();
  await settle();
  await userEvent.keyboard("{Enter}");
  expect(posted(server, "/verify")).toHaveLength(0);
  const dateInput = screen.getByLabelText(/collection date/i);
  await userEvent.type(dateInput, "2023-09-11");
  expect(btn).toBeEnabled();
  await userEvent.click(btn);
  await waitFor(() => expect(posted(server, "/verify")[0]!.body).toEqual({ version: 1, collection_date: "2023-09-11" }));
  expect(screen.getByRole("status")).toHaveTextContent(/verified/i);
});
