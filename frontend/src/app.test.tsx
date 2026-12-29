import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { Span } from "./api";
import { metric, ms, percent } from "./format";
import { buildTree } from "./tree";

const span = (id: string, parent: string | null): Span => ({ span_id: id, parent_span_id: parent, name: id, category: "tool", kind: "INTERNAL", start_ns: 1, end_ns: 2, duration_ms: 1, status: "ok", status_message: null, attributes: {}, events: [] });
const respond = (routes: Record<string, unknown>, status = 200) =>
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const key = Object.keys(routes).find((k) => String(url).startsWith(`/api${k}`));
    return new Response(JSON.stringify(key ? routes[key] : { detail: "missing" }), { status: key ? status : 404 });
  }));
const open = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);

beforeEach(() => { localStorage.clear(); sessionStorage.clear(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("buildTree", () => {
  it("nests children", () => expect(buildTree([span("a", null), span("b", "a"), span("c", "b")]).map((r) => r.depth)).toEqual([0, 1, 2]));
  it("keeps orphans and flags them", () => expect(buildTree([span("a", "gone")])[0]).toMatchObject({ depth: 0, orphan: true }));
  it("shows every span in a cycle once", () => expect(buildTree([span("a", "b"), span("b", "a")])).toHaveLength(2));
});

describe("format", () => {
  it("never shows missing values as zero", () => {
    expect(ms(null)).toBe("Not available");
    expect(percent(undefined)).toBe("Not available");
    expect(metric({ value: null, unit: "tokens", samples: 0, missing: 3 })).toBe("Not available");
  });
  it("formats units", () => { expect(ms(12345)).toBe("12.3 s"); expect(metric({ value: 0.9167, unit: "ratio", samples: 12, missing: 0 })).toBe("91.7%"); });
});

const rubric = { version: "v", scale: { 1: "Bad", 5: "Good" }, criteria: [{ id: "x", question: "Is it right?" }] };
const item = { item_id: "run:kn", task: "Task text", answer: "Answer text", sources: [], reference: null, label: null, judge: null };

describe("pages", () => {
  it("states that agreement is not measured without labels", async () => {
    respond({ "/calibration": { status: "not_measured", items: 24, judged_items: 24, judge_errors: 0, labelled_items: 0, reviewers: 0, minimum_items: 20, metrics: null, intervals: {}, points: [], disagreements: [], limitations: ["No human labels have been collected, so agreement is not measured."], judge: { name: "j", version: "1", hash: "h", model: "m", pass_mean: 4, pass_minimum: 3 } } });
    open("/calibration");
    expect(await screen.findByText(/agreement is not measured/)).toBeInTheDocument();
    expect(screen.queryByText("Cohen's kappa")).not.toBeInTheDocument();
  });
  it("hides the judge until the review is finished", async () => {
    localStorage.setItem("traceeval-reviewer", "MM");
    respond({ "/annotation/items": { rubric, labelled: 0, finished: false, items: [item] } });
    open("/annotate");
    expect(await screen.findByText("Answer text")).toBeInTheDocument();
    expect(screen.queryByText("LLM judge")).not.toBeInTheDocument();
  });
  it("offers to finish only when every answer is labelled", async () => {
    localStorage.setItem("traceeval-reviewer", "MM");
    const label = { score: 4, passed: true, content_correct: true, follows_rules: false, justification: "Fine" };
    respond({ "/annotation/items": { rubric, labelled: 1, finished: false, items: [{ ...item, label }] } });
    open("/annotate");
    expect(await screen.findByRole("button", { name: "Finish and show the judge" })).toBeInTheDocument();
    expect(screen.queryByText("LLM judge")).not.toBeInTheDocument();
  });
  it("requires a score before saving a label", async () => {
    localStorage.setItem("traceeval-reviewer", "MM");
    respond({ "/annotation/items": { rubric, labelled: 0, finished: false, items: [item] } });
    open("/annotate");
    fireEvent.change(await screen.findByRole("textbox"), { target: { value: "A good reason" } });
    fireEvent.click(screen.getByRole("button", { name: "Save and continue" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Answer all four questions");
    expect(vi.mocked(fetch).mock.calls.every(([, o]) => (o as RequestInit)?.method !== "POST")).toBe(true);
  });
  it("shows a failed gate with its reason", async () => {
    respond({ "/runs": { items: [], active: [] }, "/gates": { configs: {}, decisions: [{ gate_id: "g", created_at: "2026-12-29T10:00:00Z", gate: { name: "pr", version: "1" }, passed: false, exit_code: 1, summary: "1 of 1 required criteria failed.", source: "local", candidate: { run_id: "r", agent: "support-agent", version: "1.2.0" }, baseline: null, comparison: null, criteria: [{ id: "a", metric: "task_success_rate", type: "min", limit: 0.9, actual: 0.3, required: true, status: "fail", explanation: "Measured 0.3" }] }] } });
    open("/gates");
    expect(await screen.findByText("Gate failed")).toBeInTheDocument();
    expect(screen.getByText("Measured 0.3")).toBeInTheDocument();
  });
  it("shows server errors", async () => { respond({}); open("/health"); expect(await screen.findByRole("alert")).toHaveTextContent("missing"); });
  it("asks for a token after a 401", async () => { respond({ "/overview": {} }, 401); open("/"); await waitFor(() => expect(screen.getByText("Enter access token")).toBeInTheDocument()); });
});
