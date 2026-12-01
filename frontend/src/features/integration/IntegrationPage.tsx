import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, PlugZap, RefreshCw, ShoppingCart, Users, Webhook, XCircle } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader } from "../../components/ui/card";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/feedback";
import { PageHeader } from "../../components/ui/layout-bits";
import { Table, TBody, TD, TH, THead, TR } from "../../components/ui/table";
import { api, errorMessage } from "../../lib/api";
import { formatDateTime, relativeTime, titleCase } from "../../lib/format";
import { useIntegrationStatus } from "../../lib/queries";
import type { ConnectionTest, SyncJob, SyncStats } from "../../lib/types";
import { useAuth } from "../auth/auth";

const STATUS_TONE = { succeeded: "emerald", partial: "amber", failed: "rose", running: "sky", processed: "emerald", received: "sky" } as const;

function stats(s?: SyncStats) {
  if (!s) return "—";
  return `${s.fetched} fetched · ${s.created} new · ${s.updated} updated · ${s.unchanged} unchanged${s.failed ? ` · ${s.failed} failed` : ""}`;
}

function Check({ ok, label }: { ok: boolean; label: string }) {
  return (
    <li className="flex items-center gap-2 text-sm">
      {ok ? <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" /> : <XCircle className="h-4 w-4 text-slate-400" aria-hidden="true" />}
      <span className={ok ? "text-slate-700" : "text-slate-500"}>{label}</span>
    </li>
  );
}

export function IntegrationPage() {
  const { isAdmin } = useAuth();
  const qc = useQueryClient();
  const { data, isPending, error, refetch } = useIntegrationStatus();
  const refresh = () => { for (const k of ["integration", "dashboard", "customers", "orders", "customer", "order"]) void qc.invalidateQueries({ queryKey: [k] }); };

  const sync = useMutation({
    mutationFn: (kind: "full" | "customers" | "orders") => api.post<SyncJob>("/sync", { kind }),
    onSuccess: (job) => {
      refresh();
      const msg = `Sync ${job.status}: ${stats(job.stats.orders ?? job.stats.customers)}`;
      if (job.status === "succeeded") toast.success(msg);
      else if (job.status === "partial") toast.warning(`${msg}. See the errors below.`);
      else toast.error(`Sync failed: ${job.error_summary}`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const test = useMutation({
    mutationFn: () => api.post<ConnectionTest>("/integration/test-connection"),
    onSuccess: (r) => (r.ok ? toast.success(r.message) : toast.error(r.message)),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const simulate = useMutation({
    mutationFn: () => api.post<{ woo_order_id: number; webhook: { status: string } | null }>("/integration/demo/simulate-order", {},
      { deliver_webhook: true }),
    onSuccess: (r) => { refresh(); toast.success(`Demo store: order ${r.woo_order_id} placed, signed webhook ${r.webhook?.status ?? "not sent"}`); },
    onError: (e) => toast.error(errorMessage(e)),
  });

  if (isPending) return <LoadingBlock />;
  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />;

  const demo = data.mode === "demo";
  return (
    <>
      <PageHeader title="WooCommerce integration" description="REST API v3 sync, signed webhooks and job history."
        actions={<Badge tone={demo ? "amber" : "emerald"} icon={<PlugZap className="h-3 w-3" />}>{demo ? "Demo store" : "Live store"}</Badge>} />

      {data.gateway_error && (
        <div role="alert" className="mb-6 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{data.gateway_error}</div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader title="Connection" />
          <CardContent className="space-y-4">
            <ul className="space-y-2">
              <Check ok label={demo ? "Demo mode: synthetic store, no credentials needed" : `Store: ${data.store_url}`} />
              {!demo && <Check ok={data.credentials_configured} label="Consumer key and secret configured (.env)" />}
              <Check ok={data.webhook_secret_configured} label="Webhook secret configured" />
              <Check ok={data.synced_orders > 0} label={`${data.synced_customers} customers and ${data.synced_orders} orders synced`} />
            </ul>
            <Button variant="secondary" size="sm" icon={<RefreshCw className="h-4 w-4" />} loading={test.isPending} onClick={() => test.mutate()}>
              Test connection
            </Button>
            <p className="text-xs text-slate-500">Credentials live only in the server&apos;s <code>.env</code> file and are never shown here.</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader title="Synchronise" description={isAdmin ? "Safe to run again: records are upserted, never duplicated" : "Admins can run syncs"} />
          <CardContent className="space-y-3">
            <Button className="w-full justify-center" icon={<Download className="h-4 w-4" />} disabled={!isAdmin}
              loading={sync.isPending && sync.variables === "full"} onClick={() => sync.mutate("full")}>Full import (customers + orders)</Button>
            <Button className="w-full justify-center" variant="secondary" icon={<Users className="h-4 w-4" />} disabled={!isAdmin}
              loading={sync.isPending && sync.variables === "customers"} onClick={() => sync.mutate("customers")}>Sync customers (full scan)</Button>
            <Button className="w-full justify-center" variant="secondary" icon={<ShoppingCart className="h-4 w-4" />} disabled={!isAdmin}
              loading={sync.isPending && sync.variables === "orders"} onClick={() => sync.mutate("orders")}>Sync orders (changed since last run)</Button>
            <p className="text-xs text-slate-500">Order cursor: {data.orders_cursor ? formatDateTime(data.orders_cursor) : "not set (next order sync is a full pass)"}</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader title="Webhooks" />
          <CardContent className="space-y-3 text-sm text-slate-600">
            <p>Point WooCommerce webhooks (topics <code>customer.*</code> and <code>order.*</code>) at:</p>
            <code className="block break-all rounded-lg bg-slate-100 p-2 text-xs">{`<your-public-url>${data.webhook_url_path}`}</code>
            <p className="text-xs text-slate-500">Signatures (HMAC-SHA256) are verified. Each event triggers a fresh fetch of the record; scheduled syncs remain the source of truth.</p>
            {demo && isAdmin && (
              <Button size="sm" variant="secondary" icon={<Webhook className="h-4 w-4" />} loading={simulate.isPending} onClick={() => simulate.mutate()}>
                Simulate a new store order
              </Button>
            )}
          </CardContent>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader title="Sync history" />
        {data.last_jobs.length === 0 ? <EmptyState title="No syncs yet" description="Run a full import to bring in your store data." /> : (
          <Table aria-label="Sync jobs">
            <THead><tr><TH>Started</TH><TH>Type</TH><TH>Status</TH><TH>Customers</TH><TH>Orders</TH></tr></THead>
            <TBody>
              {data.last_jobs.map((j) => (
                <TR key={j.id}>
                  <TD title={formatDateTime(j.started_at)}>{relativeTime(j.started_at)}</TD>
                  <TD>{titleCase(j.kind)} · {j.trigger} · {j.mode}</TD>
                  <TD><Badge tone={STATUS_TONE[j.status as keyof typeof STATUS_TONE] ?? "slate"}>{titleCase(j.status)}</Badge>
                    {j.error_summary && <p className="mt-1 max-w-xs whitespace-normal text-xs text-rose-600">{j.error_summary}</p>}</TD>
                  <TD className="whitespace-normal text-xs">{stats(j.stats.customers)}</TD>
                  <TD className="whitespace-normal text-xs">{stats(j.stats.orders)}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
      </Card>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Recent sync errors" />
          {data.recent_errors.length === 0 ? <EmptyState icon={<CheckCircle2 className="h-6 w-6" />} title="No errors" /> : (
            <ul className="divide-y divide-slate-100">
              {data.recent_errors.map((e) => (
                <li key={e.id} className="px-5 py-3 text-sm">
                  <p className="font-medium text-slate-800">{titleCase(e.resource)} {e.woo_id ?? ""}</p>
                  <p className="text-rose-700">{e.message}</p>
                  <p className="text-xs text-slate-500">{relativeTime(e.created_at)}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card>
          <CardHeader title="Recent webhook events" />
          {data.recent_webhooks.length === 0 ? <EmptyState icon={<Webhook className="h-6 w-6" />} title="No webhooks received yet" /> : (
            <ul className="divide-y divide-slate-100">
              {data.recent_webhooks.map((w) => (
                <li key={w.id} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                  <div>
                    <p className="font-medium text-slate-800">{w.topic} · #{w.resource_id}</p>
                    <p className="text-xs text-slate-500">{relativeTime(w.received_at)}{w.error ? ` · ${w.error}` : ""}</p>
                  </div>
                  <Badge tone={STATUS_TONE[w.status as keyof typeof STATUS_TONE] ?? "rose"}>{titleCase(w.status)}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
