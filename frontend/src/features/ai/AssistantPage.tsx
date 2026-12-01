import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bot, Check, ChevronDown, ChevronRight, ShieldCheck, Sparkles, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import { ProviderBadge } from "../../components/domain";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader } from "../../components/ui/card";
import { EmptyState, ErrorState, LoadingBlock, Spinner } from "../../components/ui/feedback";
import { Select } from "../../components/ui/form";
import { PageHeader } from "../../components/ui/layout-bits";
import { api, errorMessage } from "../../lib/api";
import { formatDateTime, relativeTime } from "../../lib/format";
import { useAIStatus, useProposals, useRun, useRuns } from "../../lib/queries";
import type { AIRunDetail, Proposal } from "../../lib/types";

const ACTION_LABEL = { create_follow_up: "Create follow-up", add_tag: "Add tag", draft_message: "Save draft message" } as const;

function ProposalCard({ p }: { p: Proposal }) {
  const qc = useQueryClient();
  const decide = useMutation({
    mutationFn: (approve: boolean) => api.post<Proposal>(`/ai/proposals/${p.id}/${approve ? "approve" : "reject"}`, approve ? {} : { reason: null }),
    onSuccess: (res, approve) => {
      toast.success(approve ? (p.action_type === "draft_message" ? "Approved: draft saved (not sent)" : "Approved and applied") : "Proposal rejected");
      for (const k of ["ai", "follow-ups", "communications", "customer", "customers", "dashboard"]) void qc.invalidateQueries({ queryKey: [k] });
      return res;
    },
    onError: (e) => { toast.error(errorMessage(e)); void qc.invalidateQueries({ queryKey: ["ai"] }); },
  });
  const pl = p.payload;
  return (
    <li className="px-5 py-4">
      <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="violet">{ACTION_LABEL[p.action_type]}</Badge>
            <Link to={`/customers/${p.customer_id}`} className="text-sm font-medium text-slate-900 hover:text-indigo-600">{p.customer_name}</Link>
            {p.provider && <ProviderBadge provider={p.provider} />}
          </div>
          <div className="mt-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">
            {p.action_type === "create_follow_up" && (<><strong>{pl.title}</strong> · due in {pl.due_in_days} day(s){pl.notes ? <p className="mt-1 text-slate-500">{pl.notes}</p> : null}</>)}
            {p.action_type === "add_tag" && <>Add tag <strong>{pl.tag}</strong></>}
            {p.action_type === "draft_message" && (<><p className="text-xs uppercase text-slate-500">{pl.channel} draft{pl.subject ? `: ${pl.subject}` : ""}</p><p className="mt-1 whitespace-pre-wrap">{pl.body}</p></>)}
          </div>
          <p className="mt-2 text-xs text-slate-500"><span className="font-medium text-slate-600">Why:</span> {p.rationale}</p>
        </div>
        <div className="flex gap-2 md:flex-col">
          <Button size="sm" variant="success" icon={<Check className="h-4 w-4" />} loading={decide.isPending && decide.variables === true}
            disabled={decide.isPending} onClick={() => decide.mutate(true)}>Approve</Button>
          <Button size="sm" variant="secondary" icon={<X className="h-4 w-4" />} loading={decide.isPending && decide.variables === false}
            disabled={decide.isPending} onClick={() => decide.mutate(false)}>Reject</Button>
        </div>
      </div>
    </li>
  );
}

function RunLog({ runId }: { runId: number }) {
  const { data, isPending } = useRun(runId);
  if (isPending || !data) return <div className="px-5 py-3"><Spinner label="Loading tool log…" /></div>;
  return (
    <div className="border-t border-slate-100 bg-slate-50/60 px-5 py-3">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Tool calls ({data.tool_calls.length})</p>
      <ol className="space-y-1 font-mono text-xs">
        {data.tool_calls.map((c, i) => (
          <li key={i} className={c.ok ? "text-slate-700" : "text-rose-700"}>
            {i + 1}. {c.tool}({Object.entries(c.input).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ").slice(0, 120)}) → {c.result_summary} <span className="text-slate-400">{c.ms}ms</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function AssistantPage() {
  const qc = useQueryClient();
  const status = useAIStatus();
  const pending = useProposals("pending");
  const runs = useRuns();
  const [maxCustomers, setMaxCustomers] = useState(5);
  const [openRun, setOpenRun] = useState<number | null>(null);

  const run = useMutation({
    mutationFn: () => api.post<AIRunDetail>("/ai/follow-up-agent/run", { max_customers: maxCustomers }),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: ["ai"] });
      if (res.status === "failed") toast.error(`Sweep failed: ${res.error}`);
      else toast.success(`${res.proposals_count} proposal(s) ready for your review`);
      setOpenRun(res.id);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <>
      <PageHeader title="AI Assistant" description="A follow-up agent reviews at-risk, lapsed and loyal customers and proposes next steps for you to approve."
        actions={status.data && <ProviderBadge provider={status.data.provider} model={status.data.model} />} />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <Card>
            <CardHeader title={<span className="flex items-center gap-2"><Sparkles className="h-4 w-4 text-violet-500" aria-hidden="true" />Follow-up sweep</span>}
              description="The agent only reads CRM data and proposes actions. Nothing changes until you approve it." />
            <CardContent className="flex flex-wrap items-end gap-3">
              <label className="text-sm text-slate-700">
                <span className="mb-1 block font-medium">Customers to review</span>
                <Select value={maxCustomers} onChange={(e) => setMaxCustomers(Number(e.target.value))} className="w-32">
                  {[3, 5, 8, 10].map((n) => <option key={n} value={n}>{n}</option>)}
                </Select>
              </label>
              <Button icon={<Bot className="h-4 w-4" />} loading={run.isPending} onClick={() => run.mutate()}>Run follow-up sweep</Button>
              {status.data && !status.data.live && (
                <p className="w-full text-xs text-slate-500">No ANTHROPIC_API_KEY is set, so a deterministic rules engine runs the sweep. It is labelled
                  &quot;Rules-based&quot; and does not use an AI model.</p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader title="Waiting for your approval" description={pending.data ? `${pending.data.total} pending` : undefined} />
            {pending.isPending ? <LoadingBlock /> : pending.error ? <ErrorState error={pending.error} /> : pending.data.items.length === 0 ? (
              <EmptyState icon={<ShieldCheck className="h-6 w-6" />} title="No pending proposals" description="Run a sweep to get suggestions." />
            ) : (
              <ul className="divide-y divide-slate-100">{pending.data.items.map((p) => <ProposalCard key={p.id} p={p} />)}</ul>
            )}
          </Card>
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Guardrails" />
            <CardContent>
              <ul className="space-y-2 text-sm text-slate-600">
                {["Read-only tools plus propose-only actions", "No tool can contact customers or write to WooCommerce",
                  "Every input is validated server-side; limits on turns and proposals", "Each tool call is logged; every decision is audited",
                  "Customer contact details are never sent to the model"].map((g) => (
                  <li key={g} className="flex gap-2"><ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />{g}</li>
                ))}
              </ul>
            </CardContent>
          </Card>
          <Card>
            <CardHeader title="Recent runs" />
            {runs.isPending ? <LoadingBlock /> : !runs.data?.items.length ? <EmptyState title="No runs yet" /> : (
              <ul className="divide-y divide-slate-100">
                {runs.data.items.map((r) => (
                  <li key={r.id}>
                    <button className="flex w-full items-start gap-2 px-5 py-3 text-left hover:bg-slate-50" aria-expanded={openRun === r.id}
                      onClick={() => setOpenRun(openRun === r.id ? null : r.id)}>
                      {openRun === r.id ? <ChevronDown className="mt-0.5 h-4 w-4 text-slate-400" /> : <ChevronRight className="mt-0.5 h-4 w-4 text-slate-400" />}
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2 text-sm">
                          <span className="font-medium text-slate-900">{r.kind === "insight" ? "Insight" : "Follow-up sweep"}</span>
                          <Badge tone={r.status === "succeeded" ? "emerald" : r.status === "failed" ? "rose" : "sky"}>{r.status}</Badge>
                        </div>
                        <p className="text-xs text-slate-500" title={formatDateTime(r.started_at)}>
                          {relativeTime(r.started_at)} · {r.provider === "rules" ? "rules-based" : r.model} · {r.proposals_count} proposal(s)
                        </p>
                        {r.summary && <p className="mt-1 text-xs text-slate-600">{r.summary}</p>}
                        {r.error && <p className="mt-1 text-xs text-rose-600">{r.error}</p>}
                      </div>
                    </button>
                    {openRun === r.id && r.kind === "follow_up_agent" && <RunLog runId={r.id} />}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
