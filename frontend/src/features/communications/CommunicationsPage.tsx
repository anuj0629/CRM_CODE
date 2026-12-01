import { MessageSquarePlus, MessagesSquare, Search } from "lucide-react";
import { useState } from "react";

import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { EmptyState, ErrorState, Pagination, SkeletonRows } from "../../components/ui/feedback";
import { Input, Select } from "../../components/ui/form";
import { PageHeader } from "../../components/ui/layout-bits";
import { CHANNEL_LABELS, COMM_STATUS_LABELS } from "../../lib/format";
import { useDebounced } from "../../lib/hooks";
import { useCommunications } from "../../lib/queries";
import type { Communication } from "../../lib/types";
import { CommunicationItem, LogCommunicationDialog, PostToWooDialog } from "./components";

export function CommunicationsPage() {
  const [search, setSearch] = useState("");
  const [channel, setChannel] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [logging, setLogging] = useState(false);
  const [posting, setPosting] = useState<Communication | null>(null);
  const q = useDebounced(search);
  const { data, isPending, error, refetch } = useCommunications({ q, channel, status, page, page_size: 20 });

  return (
    <>
      <PageHeader
        title="Communications"
        description="Every recorded call, e-mail, meeting and internal note. Recording is not sending: only order notes can be posted to WooCommerce."
        actions={<Button icon={<MessageSquarePlus className="h-4 w-4" />} onClick={() => setLogging(true)}>Log communication</Button>}
      />
      <Card>
        <div className="flex flex-col gap-3 border-b border-slate-100 p-4 md:flex-row">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
            <Input value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} placeholder="Search subject, text or customer…"
              aria-label="Search communications" className="pl-9" />
          </div>
          <Select aria-label="Channel" value={channel} onChange={(e) => { setChannel(e.target.value); setPage(1); }} className="md:w-44">
            <option value="">All types</option>
            {Object.entries(CHANNEL_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
          <Select aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} className="md:w-52">
            <option value="">All statuses</option>
            {Object.entries(COMM_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </div>
        {isPending ? <SkeletonRows cols={2} /> : error ? <ErrorState error={error} onRetry={() => void refetch()} /> : data.items.length === 0 ? (
          <EmptyState icon={<MessagesSquare className="h-6 w-6" />} title="No communications found"
            action={<Button onClick={() => setLogging(true)}>Log the first one</Button>} />
        ) : (
          <>
            <ul className="divide-y divide-slate-100">{data.items.map((c) => <CommunicationItem key={c.id} comm={c} onPost={setPosting} />)}</ul>
            <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
      <LogCommunicationDialog open={logging} onOpenChange={setLogging} />
      <PostToWooDialog comm={posting} onOpenChange={(o) => !o && setPosting(null)} />
    </>
  );
}
