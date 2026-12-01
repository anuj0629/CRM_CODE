import { Bot, Cpu, FileText, Mail, MessageSquare, Phone, StickyNote, Store, Users } from "lucide-react";

import { COMM_STATUS_LABELS, SOURCE_LABELS, STAGE_LABELS, titleCase } from "../lib/format";
import type { Channel, CommunicationStatus, LifecycleStage, Tag } from "../lib/types";
import { Badge, TONES, type Tone } from "./ui/badge";

const STAGE_TONES: Record<LifecycleStage, Tone> = {
  lead: "slate", new: "sky", active: "emerald", loyal: "indigo", at_risk: "amber", lapsed: "rose",
};

export function LifecycleBadge({ stage }: { stage: LifecycleStage }) {
  return <Badge tone={STAGE_TONES[stage]}>{STAGE_LABELS[stage]}</Badge>;
}

const ORDER_TONES: Record<string, Tone> = {
  completed: "emerald", processing: "sky", "on-hold": "amber", pending: "slate", cancelled: "rose",
  failed: "rose", refunded: "violet", trash: "slate",
};

export function OrderStatusBadge({ status }: { status: string }) {
  return <Badge tone={ORDER_TONES[status] ?? "slate"}>{titleCase(status)}</Badge>;
}

const COMM_TONES: Record<CommunicationStatus, Tone> = {
  logged: "slate", draft: "amber", posted_to_woocommerce: "emerald", simulated: "teal", failed: "rose",
};

export function CommStatusBadge({ status }: { status: CommunicationStatus }) {
  return <Badge tone={COMM_TONES[status]}>{COMM_STATUS_LABELS[status]}</Badge>;
}

export function SourceBadge({ source }: { source: string }) {
  const icon = source === "woocommerce" ? <Store className="h-3 w-3" /> : <Users className="h-3 w-3" />;
  return <Badge tone={source === "woocommerce" ? "indigo" : "slate"} icon={icon}>{SOURCE_LABELS[source] ?? source}</Badge>;
}

export function TagChip({ tag, onRemove }: { tag: Tag; onRemove?: () => void }) {
  const tone = (tag.color in TONES ? tag.color : "slate") as Tone;
  return (
    <Badge tone={tone}>
      {tag.name}
      {onRemove && (
        <button onClick={onRemove} className="-mr-0.5 ml-0.5 rounded-full px-0.5 hover:bg-black/10" aria-label={`Remove tag ${tag.name}`}>
          ×
        </button>
      )}
    </Badge>
  );
}

export function ProviderBadge({ provider, model }: { provider: "claude" | "rules"; model?: string | null }) {
  return provider === "claude" ? (
    <Badge tone="violet" icon={<Bot className="h-3 w-3" />} title={model ?? undefined}>Claude{model ? ` · ${model}` : ""}</Badge>
  ) : (
    <Badge tone="slate" icon={<Cpu className="h-3 w-3" />} title="Deterministic rules engine: no AI model was used">
      Rules-based (no AI model)
    </Badge>
  );
}

export function ChannelIcon({ channel, className = "h-4 w-4" }: { channel: Channel; className?: string }) {
  const icons = {
    email: Mail, phone: Phone, sms: MessageSquare, meeting: Users, internal_note: StickyNote, woo_order_note: FileText,
  } as const;
  const Icon = icons[channel] ?? FileText;
  return <Icon className={className} aria-hidden="true" />;
}

export function Avatar({ name, size = "md" }: { name: string; size?: "md" | "lg" }) {
  const letters = name.trim().split(/\s+/).map((p) => p[0]).slice(0, 2).join("").toUpperCase() || "?";
  return (
    <span
      aria-hidden="true"
      className={
        size === "lg"
          ? "flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-lg font-semibold text-indigo-700"
          : "flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-50 text-xs font-semibold text-indigo-700"
      }
    >
      {letters}
    </span>
  );
}
