import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Sparkles } from "lucide-react";
import { toast } from "sonner";

import { ProviderBadge } from "../../components/domain";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader } from "../../components/ui/card";
import { Spinner } from "../../components/ui/feedback";
import { api, errorMessage } from "../../lib/api";
import { relativeTime, titleCase } from "../../lib/format";
import { keys, useAIStatus, useLatestInsight, useTags } from "../../lib/queries";
import type { CustomerDetail, Insight } from "../../lib/types";

const RISK_TONE = { low: "emerald", medium: "amber", high: "rose" } as const;
const PRIORITY_TONE = { high: "rose", medium: "amber", low: "slate" } as const;

export function InsightPanel({ customer }: { customer: CustomerDetail }) {
  const qc = useQueryClient();
  const insight = useLatestInsight(customer.id);
  const status = useAIStatus();
  const tags = useTags();

  const generate = useMutation({
    mutationFn: () => api.post<Insight>(`/customers/${customer.id}/insights`),
    onSuccess: (data) => qc.setQueryData(keys.insight(customer.id), data),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const addTag = useMutation({
    mutationFn: (tagId: number) => api.post<CustomerDetail>(`/customers/${customer.id}/tags/${tagId}`),
    onSuccess: (updated) => {
      qc.setQueryData(keys.customer(customer.id), updated);
      void qc.invalidateQueries({ queryKey: keys.activities(customer.id) });
      toast.success("Tag added");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const brief = insight.data?.brief;
  const have = new Set(customer.tags.map((t) => t.name));

  return (
    <Card>
      <CardHeader
        title={<span className="flex items-center gap-2"><Sparkles className="h-4 w-4 text-violet-500" aria-hidden="true" />Customer insight</span>}
        description={status.data ? <span className="mt-1 inline-block"><ProviderBadge provider={status.data.provider} model={status.data.model} /></span> : undefined}
        action={
          <Button size="sm" variant="secondary" loading={generate.isPending} onClick={() => generate.mutate()}>
            {brief ? "Refresh" : "Generate"}
          </Button>
        }
      />
      <CardContent className="space-y-4 text-sm">
        {insight.isPending ? (
          <Spinner label="Loading insight…" />
        ) : !brief ? (
          <p className="text-slate-500">
            Generate a short brief covering risk, key signals and recommended next steps, based on this customer&apos;s orders and
            conversations.
          </p>
        ) : (
          <>
            <div className="flex items-center gap-2">
              <Badge tone={RISK_TONE[brief.risk_level]}>{titleCase(brief.risk_level)} risk</Badge>
              <span className="text-xs text-slate-500">
                {insight.data?.provider === "rules" ? "Rules-based" : "Claude"} · {relativeTime(insight.data?.created_at)}
              </span>
            </div>
            <p className="text-slate-700">{brief.summary}</p>
            <p className="text-xs text-slate-500">{brief.risk_reason}</p>
            {brief.signals.length > 0 && (
              <div>
                <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">Signals</h3>
                <ul className="list-disc space-y-1 pl-5 text-slate-600">{brief.signals.map((s) => <li key={s}>{s}</li>)}</ul>
              </div>
            )}
            {brief.next_best_actions.length > 0 && (
              <div>
                <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">Next best actions</h3>
                <ul className="space-y-2">
                  {brief.next_best_actions.map((a, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <Badge tone={PRIORITY_TONE[a.priority]}>{titleCase(a.priority)}</Badge>
                      <span className="text-slate-700">{a.description}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {brief.suggested_tags.filter((t) => !have.has(t)).length > 0 && (
              <div>
                <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">Suggested tags</h3>
                <div className="flex flex-wrap gap-2">
                  {brief.suggested_tags.filter((t) => !have.has(t)).map((name) => {
                    const tag = tags.data?.find((t) => t.name === name);
                    return (
                      <Button key={name} size="sm" variant="secondary" icon={<Plus className="h-3.5 w-3.5" />}
                        disabled={!tag} loading={addTag.isPending && addTag.variables === tag?.id}
                        onClick={() => tag && addTag.mutate(tag.id)}>
                        {name}
                      </Button>
                    );
                  })}
                </div>
                <p className="mt-1.5 text-xs text-slate-500">Suggestions are only applied when you click them.</p>
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}
