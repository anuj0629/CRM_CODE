import { Search, ShoppingBag } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { OrderStatusBadge } from "../../components/domain";
import { Card } from "../../components/ui/card";
import { EmptyState, ErrorState, Pagination, SkeletonRows } from "../../components/ui/feedback";
import { Input, Select } from "../../components/ui/form";
import { PageHeader } from "../../components/ui/layout-bits";
import { Table, TBody, TD, TH, THead, TR } from "../../components/ui/table";
import { formatDate, formatMoney, titleCase } from "../../lib/format";
import { useDebounced } from "../../lib/hooks";
import { useOrders } from "../../lib/queries";
import { cn } from "../../lib/utils";

const STATUSES = ["pending", "processing", "on-hold", "completed", "cancelled", "refunded", "failed", "trash"];

export function OrdersPage() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const [search, setSearch] = useState(params.get("q") ?? "");
  const q = useDebounced(search);
  const status = params.get("status") ?? "";
  const from = params.get("from") ?? "";
  const to = params.get("to") ?? "";
  const sort = params.get("sort") ?? "date";
  const page = Number(params.get("page") ?? 1);

  const { data, isPending, error, refetch, isFetching } = useOrders({
    q, status, sort, page, page_size: 20,
    date_from: from ? new Date(`${from}T00:00:00`).toISOString() : undefined,
    date_to: to ? new Date(`${to}T23:59:59`).toISOString() : undefined,
  });

  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next, { replace: true });
  };

  return (
    <>
      <PageHeader title="Orders" description="Synced from WooCommerce, which remains the source of truth for order data." />
      <Card>
        <div className="grid grid-cols-1 gap-3 border-b border-slate-100 p-4 md:grid-cols-[1fr_auto_auto_auto_auto]">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
            <Input value={search} onChange={(e) => { setSearch(e.target.value); update("q", e.target.value); }}
              placeholder="Order #, customer or e-mail…" aria-label="Search orders" className="pl-9" />
          </div>
          <Select aria-label="Status" value={status} onChange={(e) => update("status", e.target.value)} className="md:w-40">
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}
          </Select>
          <Input type="date" aria-label="From date" value={from} onChange={(e) => update("from", e.target.value)} className="md:w-40" />
          <Input type="date" aria-label="To date" value={to} onChange={(e) => update("to", e.target.value)} className="md:w-40" />
          <Select aria-label="Sort by" value={sort} onChange={(e) => update("sort", e.target.value)} className="md:w-40">
            <option value="date">Newest first</option>
            <option value="total">Highest total</option>
            <option value="number">Order number</option>
          </Select>
        </div>
        {isPending ? <SkeletonRows /> : error ? <ErrorState error={error} onRetry={() => void refetch()} /> : data.items.length === 0 ? (
          <EmptyState icon={<ShoppingBag className="h-6 w-6" />} title="No orders found"
            description={q || status || from || to ? "Try different filters." : "Run a WooCommerce sync to import orders."} />
        ) : (
          <div className={cn(isFetching && "opacity-70 transition-opacity")}>
            <Table aria-label="Orders">
              <THead>
                <tr>
                  <TH>Order</TH><TH>Date</TH><TH>Customer</TH><TH>Status</TH>
                  <TH className="text-right">Items</TH><TH className="text-right">Total</TH><TH className="hidden lg:table-cell">Payment</TH>
                </tr>
              </THead>
              <TBody>
                {data.items.map((o) => (
                  <TR key={o.id} onClick={() => navigate(`/orders/${o.id}`)}>
                    <TD><Link to={`/orders/${o.id}`} onClick={(e) => e.stopPropagation()} className="font-medium text-slate-900 hover:text-indigo-600">#{o.number}</Link></TD>
                    <TD>{formatDate(o.date_created_gmt)}</TD>
                    <TD>
                      {o.customer_id ? (
                        <Link to={`/customers/${o.customer_id}`} onClick={(e) => e.stopPropagation()} className="hover:text-indigo-600">
                          {o.customer_name ?? o.billing_email}
                        </Link>
                      ) : <span className="text-slate-400">Guest</span>}
                    </TD>
                    <TD><OrderStatusBadge status={o.status} /></TD>
                    <TD className="tabular text-right">{o.item_count}</TD>
                    <TD className="tabular text-right font-medium text-slate-900">{formatMoney(o.total_cents, o.currency)}</TD>
                    <TD className="hidden text-slate-500 lg:table-cell">{o.payment_method_title ?? "—"}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
            <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={(p) => update("page", String(p))} />
          </div>
        )}
      </Card>
    </>
  );
}
