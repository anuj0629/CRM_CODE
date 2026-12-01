import { ArrowLeft, MessageSquarePlus } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";

import { OrderStatusBadge } from "../../components/domain";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader } from "../../components/ui/card";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/feedback";
import { Table, TBody, TD, TH, THead, TR } from "../../components/ui/table";
import { formatDateTime, formatMoney, relativeTime } from "../../lib/format";
import { useCommunications, useOrder } from "../../lib/queries";
import type { Communication } from "../../lib/types";
import { CommunicationItem, LogCommunicationDialog, PostToWooDialog } from "../communications/components";

export function OrderDetailPage() {
  const id = Number(useParams().id);
  const { data: order, isPending, error, refetch } = useOrder(id);
  const comms = useCommunications({ order_id: id, page_size: 50 });
  const [logging, setLogging] = useState(false);
  const [posting, setPosting] = useState<Communication | null>(null);

  if (isPending) return <LoadingBlock label="Loading order…" />;
  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />;

  const money = (c: number) => formatMoney(c, order.currency);
  const subtotal = order.items.reduce((s, i) => s + i.total_cents, 0);
  const timeline = [
    { label: "Created", value: order.date_created_gmt },
    { label: "Paid", value: order.date_paid_gmt },
    { label: "Completed", value: order.date_completed_gmt },
    { label: "Last modified in WooCommerce", value: order.date_modified_gmt },
  ];

  return (
    <>
      <Link to="/orders" className="mb-4 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800">
        <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Orders
      </Link>
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight">Order #{order.number}</h1>
            <OrderStatusBadge status={order.status} />
          </div>
          <p className="mt-1 text-sm text-slate-500">
            WooCommerce order {order.woo_order_id} · placed {formatDateTime(order.date_created_gmt)} · synced {relativeTime(order.last_synced_at)}
          </p>
        </div>
        {order.customer_id && (
          <Button icon={<MessageSquarePlus className="h-4 w-4" />} onClick={() => setLogging(true)}>Add note or message</Button>
        )}
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <Card>
            <CardHeader title="Items" description={`${order.item_count} item(s)`} />
            <Table aria-label="Order items">
              <THead><tr><TH>Product</TH><TH>SKU</TH><TH className="text-right">Qty</TH><TH className="text-right">Total</TH></tr></THead>
              <TBody>
                {order.items.map((i) => (
                  <TR key={i.id}>
                    <TD className="font-medium text-slate-900">{i.name}</TD>
                    <TD className="text-slate-500">{i.sku ?? "—"}</TD>
                    <TD className="tabular text-right">{i.quantity}</TD>
                    <TD className="tabular text-right">{money(i.total_cents)}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
            <dl className="space-y-1.5 border-t border-slate-100 px-5 py-4 text-sm">
              <div className="flex justify-between"><dt className="text-slate-500">Items subtotal</dt><dd className="tabular">{money(subtotal)}</dd></div>
              {order.discount_cents > 0 && <div className="flex justify-between"><dt className="text-slate-500">Discount</dt><dd className="tabular">−{money(order.discount_cents)}</dd></div>}
              <div className="flex justify-between"><dt className="text-slate-500">Shipping</dt><dd className="tabular">{money(order.shipping_cents)}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Tax</dt><dd className="tabular">{money(order.total_tax_cents)}</dd></div>
              <div className="flex justify-between border-t border-slate-100 pt-2 text-base font-semibold"><dt>Total</dt><dd className="tabular">{money(order.total_cents)}</dd></div>
            </dl>
          </Card>
          <Card>
            <CardHeader title="Communications about this order" />
            {comms.isPending ? <LoadingBlock /> : comms.data && comms.data.items.length ? (
              <ul className="divide-y divide-slate-100">
                {comms.data.items.map((c) => <CommunicationItem key={c.id} comm={c} onPost={setPosting} showCustomer={false} />)}
              </ul>
            ) : (
              <EmptyState title="Nothing recorded yet" description="Log a note or draft a message. Drafts can be posted to WooCommerce as order notes." />
            )}
          </Card>
        </div>
        <div className="space-y-6">
          <Card>
            <CardHeader title="Customer" />
            <CardContent className="space-y-1 text-sm">
              {order.customer_id ? (
                <Link to={`/customers/${order.customer_id}`} className="font-medium text-indigo-600 hover:text-indigo-700">{order.customer_name}</Link>
              ) : <p className="text-slate-500">Guest checkout (no e-mail on order)</p>}
              <p className="text-slate-600">{[order.billing_first_name, order.billing_last_name].filter(Boolean).join(" ")}</p>
              <p className="text-slate-600">{order.billing_email}</p>
              <p className="text-slate-600">{[order.billing_city, order.billing_country].filter(Boolean).join(", ")}</p>
              <p className="pt-2 text-slate-500">Payment: {order.payment_method_title ?? "—"}</p>
              {order.customer_note && <p className="rounded-lg bg-amber-50 p-2 text-amber-900">Customer note: {order.customer_note}</p>}
            </CardContent>
          </Card>
          <Card>
            <CardHeader title="Timeline" />
            <CardContent>
              <ol className="space-y-2 text-sm">
                {timeline.map((t) => (
                  <li key={t.label} className="flex justify-between gap-3">
                    <span className="text-slate-500">{t.label}</span>
                    <span className="text-right text-slate-800">{formatDateTime(t.value)}</span>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        </div>
      </div>
      {order.customer_id && (
        <LogCommunicationDialog open={logging} onOpenChange={setLogging} customerId={order.customer_id} orderId={order.id}
          orderLabel={`order #${order.number}`} />
      )}
      <PostToWooDialog comm={posting} onOpenChange={(o) => !o && setPosting(null)} />
    </>
  );
}
