import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { formatMoney, STAGE_LABELS, STAGE_ORDER } from "../../lib/format";
import type { LifecycleStage } from "../../lib/types";

const SERIES = "#4f46e5"; // single series -> one hue (indigo-600, 6.3:1 on white); no legend, the card title names it
const GRID = "#e2e8f0";
const AXIS = "#64748b";

function shortDate(iso: string): string {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
}

interface RevenuePoint {
  date: string;
  revenue_cents: number;
}

export function RevenueChart({ data, currency }: { data: RevenuePoint[]; currency: string }) {
  const rows = data.map((d) => ({ ...d, label: shortDate(d.date), value: d.revenue_cents / 100 }));
  return (
    <figure>
      <div className="h-64" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="label" tick={{ fill: AXIS, fontSize: 12 }} tickLine={false} axisLine={{ stroke: GRID }}
              interval="preserveStartEnd" minTickGap={24} />
            <YAxis tick={{ fill: AXIS, fontSize: 12 }} tickLine={false} axisLine={false} width={56}
              tickFormatter={(v: number) => formatMoney(v * 100, currency, true)} />
            <Tooltip
              cursor={{ stroke: AXIS, strokeDasharray: "4 4" }}
              contentStyle={{ borderRadius: 8, border: `1px solid ${GRID}`, fontSize: 12 }}
              formatter={(v) => [formatMoney(Number(v) * 100, currency), "Revenue"]}
              labelFormatter={(l) => String(l)}
            />
            <Area type="monotone" dataKey="value" stroke={SERIES} strokeWidth={2} fill={SERIES} fillOpacity={0.08}
              activeDot={{ r: 5, stroke: "#fff", strokeWidth: 2 }} dot={false} isAnimationActive={false} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      {/* Accessible equivalent of the chart for screen readers */}
      <table className="sr-only">
        <caption>Revenue per day, last 30 days</caption>
        <thead><tr><th>Date</th><th>Revenue</th></tr></thead>
        <tbody>
          {rows.map((r) => <tr key={r.date}><td>{r.date}</td><td>{formatMoney(r.revenue_cents, currency)}</td></tr>)}
        </tbody>
      </table>
    </figure>
  );
}

/** Customers per lifecycle stage as direct-labelled horizontal bars (magnitude by category, one hue). */
export function StageBars({ counts, onSelect }: {
  counts: Partial<Record<LifecycleStage, number>>;
  onSelect?: (stage: LifecycleStage) => void;
}) {
  const max = Math.max(1, ...STAGE_ORDER.map((s) => counts[s] ?? 0));
  return (
    <ul className="space-y-3" aria-label="Customers by lifecycle stage">
      {STAGE_ORDER.map((stage) => {
        const value = counts[stage] ?? 0;
        return (
          <li key={stage}>
            <button
              onClick={() => onSelect?.(stage)}
              className="group block w-full text-left"
              aria-label={`${STAGE_LABELS[stage]}: ${value} customers. Show them`}
            >
              <div className="mb-1 flex items-center justify-between text-sm">
                <span className="text-slate-600 group-hover:text-slate-900">{STAGE_LABELS[stage]}</span>
                <span className="tabular font-medium text-slate-900">{value}</span>
              </div>
              <div className="h-2 rounded-full bg-slate-100">
                <div className="h-2 rounded-full bg-indigo-500 transition-all group-hover:bg-indigo-600"
                  style={{ width: `${(value / max) * 100}%` }} />
              </div>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
