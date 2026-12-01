import { Activity as ActivityIcon, AlarmClock, DollarSign, RefreshCw, ShoppingBag, Users } from "lucide-react";
import { Link, useNavigate } from "react-router";

import { OrderStatusBadge } from "../../components/domain";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader } from "../../components/ui/card";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/feedback";
import { PageHeader, StatTile } from "../../components/ui/layout-bits";
import { formatDate, formatMoney, formatNumber, relativeTime, titleCase } from "../../lib/format";
import { useDashboard } from "../../lib/queries";
import { useAuth } from "../auth/auth";
import { RevenueChart, StageBars } from "./charts";

const SYNC_TONES = { succeeded: "emerald", partial: "amber", failed: "rose", running: "sky" } as const;

export function DashboardPage() {
  const { data, isPending, error, refetch } = useDashboard();
  const { user, isAdmin } = useAuth();
  const navigate = useNavigate();

  if (isPending) return <LoadingBlock label="Loading dashboard…" />;
  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />;

  const job = data.sync.last_job;
  const header = (
    <PageHeader
      title={`Welcome back${user ? `, ${user.full_name.split(" ")[0]}` : ""}`}
      description="Your WooCommerce customers, orders and follow-ups at a glance."
      actions={
        job ? (
          <Link to="/integration" className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm shadow-sm hover:bg-slate-50">
            <RefreshCw className="h-4 w-4 text-slate-500" aria-hidden="true" />
            <span className="text-slate-600">Last sync {relativeTime(job.finished_at ?? job.started_at)}</span>
            <Badge tone={SYNC_TONES[job.status as keyof typeof SYNC_TONES] ?? "slate"}>{titleCase(job.status)}</Badge>
            {data.data_mode === "demo" && <Badge tone="amber">Demo data</Badge>}
          </Link>
        ) : undefined
      }
    />
  );

  if (data.customers_total === 0 && data.orders_total === 0) {
    return (
      <>
        {header}
        <Card>
          <EmptyState
            icon={<ShoppingBag className="h-6 w-6" />}
            title="No customers or orders yet"
            description={isAdmin ? "Run the initial import to bring in customers and orders from WooCommerce."
              : "Ask an admin to run the initial WooCommerce import."}
            action={isAdmin ? <Button onClick={() => navigate("/integration")}>Go to WooCommerce sync</Button> : undefined}
          />
        </Card>
      </>
    );
  }

  return (
    <>
      {header}
      <section aria-label="Key metrics" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile label="Customers" value={formatNumber(data.customers_total)} icon={<Users className="h-4 w-4" />}
          sub={`${data.new_customers_30d} new in the last 30 days`} />
        <StatTile label="Orders" value={formatNumber(data.orders_total)} icon={<ShoppingBag className="h-4 w-4" />}
          tone="sky" sub={`${data.orders_30d} in the last 30 days`} />
        <StatTile label="Revenue (30 days)" value={formatMoney(data.revenue_30d_cents, data.currency)} tone="emerald"
          icon={<DollarSign className="h-4 w-4" />}
          sub={`Avg. order ${formatMoney(data.avg_order_value_30d_cents, data.currency)}, paid orders only`} />
        <StatTile label="Follow-ups" value={data.follow_ups.overdue} tone="amber" icon={<AlarmClock className="h-4 w-4" />}
          sub={<Link to="/follow-ups" className="hover:text-indigo-600">overdue · {data.follow_ups.due_next_7_days} due in 7 days</Link>} />
      </section>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Revenue, last 30 days" description="Paid orders (processing, on-hold, completed) per day" />
          <CardContent><RevenueChart data={data.revenue_by_day} currency={data.currency} /></CardContent>
        </Card>
        <Card>
          <CardHeader title="Customers by lifecycle stage" description="Click a stage to see those customers" />
          <CardContent>
            <StageBars counts={data.customers_by_stage} onSelect={(stage) => navigate(`/customers?stage=${stage}`)} />
          </CardContent>
        </Card>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader title="Recent orders" action={<Link to="/orders" className="text-sm font-medium text-indigo-600 hover:text-indigo-700">View all</Link>} />
          <ul className="divide-y divide-slate-100">
            {data.recent_orders.map((o) => (
              <li key={o.id}>
                <Link to={`/orders/${o.id}`} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-slate-50">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-slate-900">#{o.number} · {o.customer_name ?? "Guest"}</p>
                    <p className="text-xs text-slate-500">{formatDate(o.date_created_gmt)}</p>
                  </div>
                  <div className="flex items-center gap-3">
                    <OrderStatusBadge status={o.status} />
                    <span className="tabular w-24 text-right text-sm font-medium">{formatMoney(o.total_cents, o.currency)}</span>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <CardHeader title="Recent activity" description="Across all customers" />
          <ul className="divide-y divide-slate-100">
            {data.recent_activity.map((a) => (
              <li key={a.id} className="flex gap-3 px-5 py-3">
                <ActivityIcon className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
                <div className="min-w-0">
                  <p className="text-sm text-slate-800">
                    <Link to={`/customers/${a.customer_id}`} className="font-medium hover:text-indigo-600">{a.customer_name}</Link>
                    {": "}{a.summary}
                  </p>
                  <p className="text-xs text-slate-500">{relativeTime(a.occurred_at)} · by {a.actor_type}</p>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader title="Orders by status" description="All synced orders" />
        <CardContent className="flex flex-wrap gap-2">
          {Object.entries(data.orders_by_status).sort((a, b) => b[1] - a[1]).map(([status, count]) => (
            <Link key={status} to={`/orders?status=${status}`} className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-1.5 hover:bg-slate-50">
              <OrderStatusBadge status={status} />
              <span className="tabular text-sm font-medium">{count}</span>
            </Link>
          ))}
        </CardContent>
      </Card>
    </>
  );
}
