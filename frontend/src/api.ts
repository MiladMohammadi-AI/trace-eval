import { useCallback, useEffect, useState } from "react";

export type Metric = { value: number | null; unit: string; samples: number; missing: number };
export type Metrics = Record<string, Metric>;
export type RunSummary = {
  run_id: string; created_at: string; execution_kind: string; model: string; has_judge: boolean; repeats: number;
  agent: { name: string; version: string; hash: string; description: string; components: Record<string, string>; model_digest: string | null };
  dataset: { name: string; version: string; hash: string; suite: string; split: string; case_ids: string[] };
  environment: Record<string, string | number>; metrics: Metrics;
};
export type Check = { evaluator: string; passed: boolean; score: number; explanation: string; evidence: Record<string, unknown>; duration_ms: number };
export type JudgeRecord = { status: string; passed: boolean | null; mean_score: number | null; scores: Record<string, number>; explanation: string; error: string | null; model: string };
export type CaseResult = {
  case_id: string; repeat: number; input: string; tags: string[]; success: boolean; score: number; evaluations: Check[]; judge: JudgeRecord | null;
  result: { output: string; error: string | null; latency_ms: number; trace_id: string | null; tool_calls: { name: string; status: string; attempts: number }[]; documents: string[] };
};
export type Run = Omit<RunSummary, "model" | "has_judge"> & { cases: CaseResult[]; judge_withheld: boolean; agent: RunSummary["agent"] & { config: { model: { id: string } } } };
export type TraceSummary = {
  trace_id: string; root_name: string | null; service: string; agent: string | null; agent_version: string | null; model: string | null; run_id: string | null; case_id: string | null;
  start_ns: number; duration_ms: number; status: string; span_count: number; error_count: number; model_calls: number; tool_calls: number; input_tokens: number | null; output_tokens: number | null;
};
export type Span = {
  span_id: string; parent_span_id: string | null; name: string; category: string; kind: string; start_ns: number; end_ns: number; duration_ms: number; status: string; status_message: string | null;
  attributes: Record<string, unknown>; events: { name: string; attributes: Record<string, unknown> }[];
};
export type Trace = TraceSummary & { spans: Span[]; issues: string[] };
export type Outcome = "improvement" | "acceptable_variation" | "warning" | "regression" | "insufficient_evidence" | "invalid_comparison";
export type RunRef = { run_id: string; agent: string; version: string; suite: string; split: string };
export type Comparison = {
  comparison_id: string; created_at: string; baseline: RunRef; candidate: RunRef; valid: boolean; invalid_reasons: string[]; notes: string[]; overall: Outcome;
  metrics: { metric: string; outcome: Outcome; baseline: number | null; candidate: number | null; worsening: number | null; interval: [number, number] | null; relative: boolean; pairs: number; explanation: string }[];
  success_test: { lost: number; gained: number; p_value: number } | null;
  config_changes: { path: string; change: string; baseline: unknown; candidate: unknown }[];
  regressed_cases: { case_id: string; failed_checks: string[] }[]; improved_cases: { case_id: string }[];
};
export type GateDecision = {
  gate_id: string; created_at: string; gate: { name: string; version: string }; passed: boolean; exit_code: number; summary: string; source: string;
  candidate: { run_id: string; agent: string; version: string }; baseline: { run_id: string; version: string } | null;
  criteria: { id: string; metric: string; type: string; limit: number; actual: number | null; required: boolean; status: string; explanation: string }[];
  comparison: Comparison | null;
};
export type GateConfig = { name: string; version: string; description: string; minimum_cases: number; on_insufficient: string; criteria: { metric: string; type: string; value: number; required: boolean }[] };

const TOKEN = "traceeval-token";

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  const token = sessionStorage.getItem(TOKEN);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (typeof options.body === "string") headers.set("Content-Type", "application/json");
  const response = await fetch(`/api${path}`, { ...options, headers });
  if (response.status === 401) {
    window.dispatchEvent(new Event("traceeval-unauthorized"));
    throw new Error("This server needs an access token.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status})`);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

export const post = <T,>(path: string, body: unknown) => api<T>(path, { method: "POST", body: JSON.stringify(body) });
export const saveToken = (token: string) => sessionStorage.setItem(TOKEN, token);

export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((v) => v + 1), []);
  useEffect(() => {
    if (!path) return;
    let current = true;
    api<T>(path).then(
      (value) => { if (current) { setData(value); setError(null); } },
      (reason: Error) => { if (current) setError(reason.message); },
    );
    return () => { current = false; };
  }, [path, version]);
  return { data, error, reload };
}

/** Authenticated downloads cannot use a plain link, because the token travels in a header. */
export async function download(path: string, filename: string) {
  const token = sessionStorage.getItem(TOKEN);
  const response = await fetch(`/api${path}`, token ? { headers: { Authorization: `Bearer ${token}` } } : {});
  if (!response.ok) throw new Error(`Download failed (${response.status})`);
  const url = URL.createObjectURL(await response.blob());
  const link = Object.assign(document.createElement("a"), { href: url, download: filename });
  link.click();
  URL.revokeObjectURL(url);
}
