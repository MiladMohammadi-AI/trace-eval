import type { Span } from "./api";

export type Row = { span: Span; depth: number; orphan: boolean };

/** Order spans depth-first. Orphans and cycles are still shown, at the top level. */
export function buildTree(spans: Span[]): Row[] {
  const ids = new Set(spans.map((s) => s.span_id));
  const children = new Map<string, Span[]>();
  const roots: Span[] = [];
  for (const span of spans) {
    if (span.parent_span_id && ids.has(span.parent_span_id)) children.set(span.parent_span_id, [...(children.get(span.parent_span_id) ?? []), span]);
    else roots.push(span);
  }
  const rows: Row[] = [];
  const seen = new Set<string>();
  const visit = (span: Span, depth: number) => {
    if (seen.has(span.span_id)) return;
    seen.add(span.span_id);
    rows.push({ span, depth, orphan: depth === 0 && span.parent_span_id !== null });
    for (const child of children.get(span.span_id) ?? []) visit(child, depth + 1);
  };
  roots.forEach((s) => visit(s, 0));
  spans.forEach((s) => visit(s, 0));
  return rows;
}
