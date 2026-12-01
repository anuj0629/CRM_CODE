import { CheckCircle2 } from "lucide-react";
import { useState } from "react";

import { Card } from "../../components/ui/card";
import { EmptyState, ErrorState, Pagination, SkeletonRows } from "../../components/ui/feedback";
import { PageHeader, Tabs } from "../../components/ui/layout-bits";
import { useFollowUps } from "../../lib/queries";
import { FollowUpRow } from "../communications/components";

type View = "overdue" | "today" | "upcoming" | "done";

const QUERY: Record<View, { status: string; due: string }> = {
  overdue: { status: "open", due: "overdue" },
  today: { status: "open", due: "today" },
  upcoming: { status: "open", due: "upcoming" },
  done: { status: "done", due: "all" },
};

export function FollowUpsPage() {
  const [view, setView] = useState<View>("overdue");
  const [mine, setMine] = useState(false);
  const [page, setPage] = useState(1);
  const { data, isPending, error, refetch } = useFollowUps({ ...QUERY[view], mine, page, page_size: 25 });
  const overdue = useFollowUps({ ...QUERY.overdue, mine, page_size: 1 });
  const today = useFollowUps({ ...QUERY.today, mine, page_size: 1 });

  return (
    <>
      <PageHeader title="Follow-ups" description="Tasks that keep customer promises on track. AI-suggested tasks appear here once you approve them."
        actions={
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" className="h-4 w-4 rounded border-slate-300 text-indigo-600" checked={mine}
              onChange={(e) => { setMine(e.target.checked); setPage(1); }} />
            Only mine
          </label>
        } />
      <Card>
        <div className="px-5 pt-2">
          <Tabs<View> label="Follow-up views" value={view} onChange={(v) => { setView(v); setPage(1); }} tabs={[
            { id: "overdue", label: "Overdue", count: overdue.data?.total },
            { id: "today", label: "Due today", count: today.data?.total },
            { id: "upcoming", label: "Upcoming" },
            { id: "done", label: "Done" },
          ]} />
        </div>
        {isPending ? <SkeletonRows cols={2} /> : error ? <ErrorState error={error} onRetry={() => void refetch()} /> : data.items.length === 0 ? (
          <EmptyState icon={<CheckCircle2 className="h-6 w-6" />} title={view === "done" ? "Nothing completed yet" : "You're all caught up"}
            description={view === "overdue" ? "No overdue follow-ups." : undefined} />
        ) : (
          <>
            <ul className="divide-y divide-slate-100">{data.items.map((f) => <FollowUpRow key={f.id} fu={f} />)}</ul>
            <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
    </>
  );
}
