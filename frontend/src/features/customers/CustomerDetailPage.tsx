import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Bot,
  CalendarPlus,
  FileText,
  MessageSquarePlus,
  Pencil,
  RefreshCw,
  ShoppingBag,
  Store,
  User,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { Avatar, LifecycleBadge, OrderStatusBadge, SourceBadge, TagChip } from "../../components/domain";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader } from "../../components/ui/card";
import { EmptyState, ErrorState, LoadingBlock, SkeletonRows } from "../../components/ui/feedback";
import { Select } from "../../components/ui/form";
import { Tabs } from "../../components/ui/layout-bits";
import { Table, TBody, TD, TH, THead, TR } from "../../components/ui/table";
import { api, errorMessage } from "../../lib/api";
import { formatDate, formatDateTime, formatMoney, relativeTime } from "../../lib/format";
import { keys, useActivities, useCommunications, useCustomer, useFollowUps, useOrders, useTags } from "../../lib/queries";
import type { Communication, CustomerDetail } from "../../lib/types";
import {
  CommunicationItem,
  FollowUpDialog,
  FollowUpRow,
  LogCommunicationDialog,
  PostToWooDialog,
} from "../communications/components";
import { CustomerFormDialog } from "./CustomerFormDialog";
import { InsightPanel } from "./InsightPanel";

type TabId = "timeline" | "orders" | "communications" | "follow-ups";

const ACTOR_ICON = { user: User, sync: RefreshCw, agent: Bot, system: FileText } as const;

function Timeline({ customerId }: { customerId: number }) {
  const { data, isPending, error } = useActivities(customerId);
  if (isPending) return <SkeletonRows rows={5} cols={2} />;
  if (error) return <ErrorState error={error} />;
  if (!data.items.length) return <EmptyState title="No activity yet" />;
  return (
    <ol className="relative space-y-0 px-5 py-4">
      {data.items.map((a, i) => {
        const Icon = ACTOR_ICON[a.actor_type] ?? FileText;
        return (
          <li key={a.id} className="relative flex gap-3 pb-5">
            {i < data.items.length - 1 && <span className="absolute left-[13px] top-7 h-full w-px bg-slate-200" aria-hidden="true" />}
            <span className="z-10 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-white ring-1 ring-slate-200">
              <Icon className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
            </span>
            <div className="min-w-0 pt-0.5">
              <p className="text-sm text-slate-800">{a.summary}</p>
              <p className="text-xs text-slate-500" title={formatDateTime(a.occurred_at)}>
                {relativeTime(a.occurred_at)} · {a.actor_type === "sync" ? "WooCommerce sync" : a.actor_type}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function CustomerOrders({ customerId }: { customerId: number }) {
  const navigate = useNavigate();
  const { data, isPending, error } = useOrders({ customer_id: customerId, page_size: 50 });
  if (isPending) return <SkeletonRows rows={4} />;
  if (error) return <ErrorState error={error} />;
  if (!data.items.length) return <EmptyState icon={<ShoppingBag className="h-6 w-6" />} title="No orders yet" />;
  return (
    <Table aria-label="Customer orders">
      <THead><tr><TH>Order</TH><TH>Date</TH><TH>Status</TH><TH className="text-right">Items</TH><TH className="text-right">Total</TH></tr></THead>
      <TBody>
        {data.items.map((o) => (
          <TR key={o.id} onClick={() => navigate(`/orders/${o.id}`)}>
            <TD className="font-medium text-slate-900">#{o.number}</TD>
            <TD>{formatDate(o.date_created_gmt)}</TD>
            <TD><OrderStatusBadge status={o.status} /></TD>
            <TD className="tabular text-right">{o.item_count}</TD>
            <TD className="tabular text-right font-medium">{formatMoney(o.total_cents, o.currency)}</TD>
          </TR>
        ))}
      </TBody>
    </Table>
  );
}

function CustomerCommunications({ customerId, onPost }: { customerId: number; onPost: (c: Communication) => void }) {
  const { data, isPending, error } = useCommunications({ customer_id: customerId, page_size: 50 });
  if (isPending) return <SkeletonRows rows={4} cols={2} />;
  if (error) return <ErrorState error={error} />;
  if (!data.items.length) return <EmptyState title="No communications recorded" description="Log calls, e-mails, meetings and internal notes." />;
  return <ul className="divide-y divide-slate-100">{data.items.map((c) => <CommunicationItem key={c.id} comm={c} onPost={onPost} showCustomer={false} />)}</ul>;
}

function CustomerFollowUps({ customerId }: { customerId: number }) {
  const { data, isPending, error } = useFollowUps({ customer_id: customerId, status: "all", page_size: 50 });
  if (isPending) return <SkeletonRows rows={3} cols={2} />;
  if (error) return <ErrorState error={error} />;
  if (!data.items.length) return <EmptyState title="No follow-ups" description="Schedule one so nothing slips through." />;
  return <ul className="divide-y divide-slate-100">{data.items.map((f) => <FollowUpRow key={f.id} fu={f} showCustomer={false} />)}</ul>;
}

function TagManager({ customer }: { customer: CustomerDetail }) {
  const qc = useQueryClient();
  const tags = useTags();
  const mutate = useMutation({
    mutationFn: ({ tagId, add }: { tagId: number; add: boolean }) =>
      add ? api.post<CustomerDetail>(`/customers/${customer.id}/tags/${tagId}`) : api.del<CustomerDetail>(`/customers/${customer.id}/tags/${tagId}`),
    onSuccess: (updated) => {
      qc.setQueryData(keys.customer(customer.id), updated);
      void qc.invalidateQueries({ queryKey: keys.activities(customer.id) });
      void qc.invalidateQueries({ queryKey: ["customers"] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const available = (tags.data ?? []).filter((t) => !customer.tags.some((c) => c.id === t.id));
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {customer.tags.map((t) => <TagChip key={t.id} tag={t} onRemove={() => mutate.mutate({ tagId: t.id, add: false })} />)}
      {available.length > 0 && (
        <Select aria-label="Add tag" value="" className="h-7 w-auto py-0 text-xs"
          onChange={(e) => e.target.value && mutate.mutate({ tagId: Number(e.target.value), add: true })}>
          <option value="">+ Add tag</option>
          {available.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </Select>
      )}
    </div>
  );
}

export function CustomerDetailPage() {
  const id = Number(useParams().id);
  const { data: customer, isPending, error, refetch } = useCustomer(id);
  const [tab, setTab] = useState<TabId>("timeline");
  const [editing, setEditing] = useState(false);
  const [logging, setLogging] = useState(false);
  const [scheduling, setScheduling] = useState(false);
  const [posting, setPosting] = useState<Communication | null>(null);

  if (isPending) return <LoadingBlock label="Loading customer…" />;
  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />;

  const aov = customer.order_count ? customer.total_spent_cents / customer.order_count : 0;
  const stats = [
    { label: "Paid orders", value: customer.order_count },
    { label: "Total spent", value: formatMoney(customer.total_spent_cents) },
    { label: "Avg. order", value: customer.order_count ? formatMoney(aov) : "—" },
    { label: "Last order", value: customer.last_order_at ? relativeTime(customer.last_order_at) : "Never" },
    { label: "Customer since", value: formatDate(customer.woo_date_created ?? customer.created_at) },
  ];

  return (
    <>
      <Link to="/customers" className="mb-4 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800">
        <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Customers
      </Link>

      <Card className="mb-6">
        <CardContent className="flex flex-col gap-5 py-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-4">
            <Avatar name={customer.full_name} size="lg" />
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl font-semibold text-slate-900">{customer.full_name}</h1>
                <LifecycleBadge stage={customer.lifecycle_stage} />
                <SourceBadge source={customer.source} />
                {customer.deleted_in_woo && <Badge tone="rose">Deleted in WooCommerce</Badge>}
              </div>
              <p className="mt-1 text-sm text-slate-500">
                {[customer.email, customer.phone, customer.company, [customer.city, customer.country].filter(Boolean).join(", ")]
                  .filter(Boolean).join(" · ") || "No contact details"}
              </p>
              <div className="mt-2"><TagManager customer={customer} /></div>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" icon={<Pencil className="h-4 w-4" />} onClick={() => setEditing(true)}>Edit</Button>
            <Button variant="secondary" icon={<CalendarPlus className="h-4 w-4" />} onClick={() => setScheduling(true)}>Follow-up</Button>
            <Button icon={<MessageSquarePlus className="h-4 w-4" />} onClick={() => setLogging(true)}>Log communication</Button>
          </div>
        </CardContent>
        <dl className="grid grid-cols-2 gap-px border-t border-slate-100 bg-slate-100 sm:grid-cols-5">
          {stats.map((s) => (
            <div key={s.label} className="bg-white px-5 py-3">
              <dt className="text-xs text-slate-500">{s.label}</dt>
              <dd className="tabular mt-0.5 text-sm font-semibold text-slate-900">{s.value}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <div className="px-5 pt-2">
            <Tabs<TabId> label="Customer sections" value={tab} onChange={setTab} tabs={[
              { id: "timeline", label: "Timeline" },
              { id: "orders", label: "Orders" },
              { id: "communications", label: "Communications" },
              { id: "follow-ups", label: "Follow-ups", count: customer.open_follow_ups },
            ]} />
          </div>
          <div role="tabpanel">
            {tab === "timeline" && <Timeline customerId={id} />}
            {tab === "orders" && <CustomerOrders customerId={id} />}
            {tab === "communications" && <CustomerCommunications customerId={id} onPost={setPosting} />}
            {tab === "follow-ups" && <CustomerFollowUps customerId={id} />}
          </div>
        </Card>

        <div className="space-y-6">
          <InsightPanel customer={customer} />
          <Card>
            <CardHeader title="Details" />
            <CardContent className="space-y-3 text-sm">
              {customer.woo_customer_id ? (
                <p className="flex gap-2 rounded-lg bg-indigo-50 p-3 text-indigo-900">
                  <Store className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Linked to WooCommerce customer #{customer.woo_customer_id}. Profile fields are synced from the store
                    {customer.last_synced_at ? ` (last ${relativeTime(customer.last_synced_at)})` : ""}.</span>
                </p>
              ) : (
                <p className="text-slate-500">This profile is managed in the CRM.</p>
              )}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Internal notes</h3>
                <p className="mt-1 whitespace-pre-wrap text-slate-700">{customer.notes || "None yet."}</p>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>

      <CustomerFormDialog open={editing} onOpenChange={setEditing} customer={customer} onSaved={() => void refetch()} />
      <LogCommunicationDialog open={logging} onOpenChange={setLogging} customerId={id} />
      <FollowUpDialog open={scheduling} onOpenChange={setScheduling} customerId={id} />
      <PostToWooDialog comm={posting} onOpenChange={(o) => !o && setPosting(null)} />
    </>
  );
}
