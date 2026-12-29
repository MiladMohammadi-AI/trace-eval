import type { ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";

export const BASELINE = "#8b5cf6";
export const CANDIDATE = "#0891b2";
const GRID = "#243047";
const TICK = { fill: "#9aa8bd", fontSize: 12 };
const TIP = { contentStyle: { background: "#182235", border: "1px solid #243047", borderRadius: 6, color: "#e6edf7" }, labelStyle: { color: "#9aa8bd" }, itemStyle: { color: "#e6edf7" } };
const legendText = (value: string) => <span style={{ color: "#e6edf7" }}>{value}</span>;

function Frame({ label, height = 260, children }: { label: string; height?: number; children: ReactNode }) {
  return <div role="img" aria-label={label} style={{ height }}><ResponsiveContainer width="100%" height="100%">{children as never}</ResponsiveContainer></div>;
}

export function PairedBars({ data, unit, label }: { data: { name: string; baseline: number | null; candidate: number | null }[]; unit: "%" | "ms"; label: string }) {
  const show = (v: unknown) => (typeof v === "number" ? `${v.toFixed(1)}${unit === "%" ? "%" : " ms"}` : "Not available");
  return (
    <Frame label={label} height={Math.max(180, data.length * 58 + 60)}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24 }} barGap={2} barCategoryGap="28%">
        <CartesianGrid horizontal={false} stroke={GRID} />
        <XAxis type="number" domain={unit === "%" ? [0, 100] : [0, "auto"]} tick={TICK} stroke={GRID} unit={unit === "%" ? "%" : ""} />
        <YAxis type="category" dataKey="name" width={150} tick={TICK} stroke={GRID} />
        <Tooltip {...TIP} formatter={show} cursor={{ fill: "#182235" }} />
        <Legend formatter={legendText} />
        <Bar name="Baseline" dataKey="baseline" fill={BASELINE} maxBarSize={16} radius={[0, 4, 4, 0]} isAnimationActive={false} />
        <Bar name="Candidate" dataKey="candidate" fill={CANDIDATE} maxBarSize={16} radius={[0, 4, 4, 0]} isAnimationActive={false} />
      </BarChart>
    </Frame>
  );
}

export function Trend({ data, limit, label }: { data: { name: string; value: number }[]; limit?: number; label: string }) {
  return (
    <Frame label={label}>
      <LineChart data={data} margin={{ left: 0, right: 24, top: 12 }}>
        <CartesianGrid vertical={false} stroke={GRID} />
        <XAxis dataKey="name" tick={TICK} stroke={GRID} />
        <YAxis domain={[0, 100]} unit="%" tick={TICK} stroke={GRID} width={48} />
        <Tooltip {...TIP} formatter={(v) => `${Number(v).toFixed(1)}%`} />
        {limit != null && <ReferenceLine y={limit} stroke="#9aa8bd" strokeWidth={1.5} strokeDasharray="6 4" label={{ value: `Minimum ${limit}%`, fill: "#9aa8bd", fontSize: 12, position: "insideBottomRight" }} />}
        <Line name="Task success" dataKey="value" stroke={CANDIDATE} strokeWidth={2} dot={{ r: 4, fill: CANDIDATE, stroke: "#111827", strokeWidth: 2 }} isAnimationActive={false} />
      </LineChart>
    </Frame>
  );
}

export function SingleBars({ data, label, unit }: { data: { name: string; value: number }[]; label: string; unit: string }) {
  return (
    <Frame label={label} height={Math.max(180, data.length * 34 + 50)}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24 }}>
        <CartesianGrid horizontal={false} stroke={GRID} />
        <XAxis type="number" tick={TICK} stroke={GRID} />
        <YAxis type="category" dataKey="name" width={190} tick={TICK} stroke={GRID} />
        <Tooltip {...TIP} formatter={(v) => `${Number(v).toLocaleString("en", { maximumFractionDigits: 2 })} ${unit}`} cursor={{ fill: "#182235" }} />
        <Bar name="Value" dataKey="value" fill={CANDIDATE} maxBarSize={18} radius={[0, 4, 4, 0]} isAnimationActive={false} />
      </BarChart>
    </Frame>
  );
}

export function AgreementScatter({ data }: { data: { human: number; judge: number }[] }) {
  return (
    <Frame label="Human score against judge score for each labelled answer" height={300}>
      <ScatterChart margin={{ left: 8, right: 24, top: 12, bottom: 20 }}>
        <CartesianGrid stroke={GRID} />
        <XAxis type="number" dataKey="human" name="Human" domain={[1, 5]} tickCount={5} tick={TICK} stroke={GRID} label={{ value: "Human score", fill: "#9aa8bd", position: "bottom", offset: 0 }} />
        <YAxis type="number" dataKey="judge" name="Judge" domain={[1, 5]} tickCount={5} tick={TICK} stroke={GRID} label={{ value: "Judge score", fill: "#9aa8bd", angle: -90, position: "insideLeft" }} />
        <Tooltip {...TIP} />
        <Scatter data={data} fill={CANDIDATE} isAnimationActive={false} />
      </ScatterChart>
    </Frame>
  );
}
