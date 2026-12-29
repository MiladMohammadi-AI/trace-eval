import type { Metric } from "./api";

export const NA = "Not available";

export const ms = (value: number | null | undefined) =>
  value == null ? NA : value >= 10000 ? `${(value / 1000).toFixed(1)} s` : value >= 100 ? `${Math.round(value).toLocaleString("en")} ms` : `${value.toFixed(value < 1 ? 2 : 1)} ms`;
export const percent = (value: number | null | undefined) => (value == null ? NA : `${(value * 100).toFixed(1)}%`);
export const count = (value: number | null | undefined) => (value == null ? NA : Math.round(value).toLocaleString("en"));
export const usd = (value: number | null | undefined) => (value == null ? NA : `$${value.toFixed(value === 0 ? 2 : 4)}`);
export const date = (value: string | number) =>
  new Date(typeof value === "number" ? value / 1e6 : value).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });

export function metric(item: Metric | undefined): string {
  if (!item || item.value == null) return NA;
  if (item.unit === "ratio") return percent(item.value);
  if (item.unit === "ms") return ms(item.value);
  if (item.unit === "tokens" || item.unit === "calls") return count(item.value);
  if (item.unit.startsWith("USD")) return usd(item.value);
  return item.value.toFixed(2);
}

const NAMES: Record<string, string> = {
  task_success_rate: "Task success", mean_score: "Mean check score", tool_selection_accuracy: "Tool selection",
  structured_output_validity: "Valid structured output", citation_accuracy: "Citations", fact_accuracy: "Facts", error_rate: "Error rate",
  latency_p50_ms: "Median latency", latency_p95_ms: "P95 latency", model_compute_p50_ms: "Median model compute", time_to_first_token_p50_ms: "Median time to first token",
  input_tokens: "Input tokens", output_tokens: "Output tokens", model_calls: "Model calls", tool_calls: "Tool calls", estimated_cost_usd: "Estimated cost",
  judge_pass_rate: "Judge pass rate", judge_mean_score: "Judge mean score",
};
export const label = (key: string) => NAMES[key] ?? key.replaceAll("_", " ");
export const sentence = (key: string) => { const text = key.replaceAll("_", " "); return text.charAt(0).toUpperCase() + text.slice(1); };
export const kind = (value: string) => (value === "llm" ? "Language model" : "Deterministic fixture");
