"use client";

import { Clock, PauseCircle, MessageSquare } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Campaign } from "@/lib/types";

const TONE = {
  warning: "bg-warning-soft text-warning border-warning-line",
  info: "bg-info-soft text-info border-info-line",
  neutral: "bg-neutral-soft text-neutral border-neutral-line",
  success: "bg-success-soft text-success border-success-line",
} as const;

export function Chip({
  tone = "neutral",
  icon: Icon,
  children,
  title,
}: {
  tone?: keyof typeof TONE;
  icon?: React.ComponentType<{ className?: string }>;
  children: React.ReactNode;
  title?: string;
}) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-4 whitespace-nowrap",
        TONE[tone],
      )}
    >
      {Icon && <Icon className="size-3" />}
      {children}
    </span>
  );
}

export function fmtHour(h: number) {
  return `${String(h).padStart(2, "0")}:00`;
}

/** Short city name from an IANA zone, e.g. "Europe/Paris" -> "Paris". */
export function tzCity(tz: string | null | undefined) {
  if (!tz) return "";
  return tz.split("/").pop()!.replace(/_/g, " ");
}

export function hasOwnWindow(c: Campaign) {
  return !!c.send_timezone && c.send_start_hour != null && c.send_end_hour != null;
}

/** Status chips shared by the campaign header and the campaign list cards. */
export function CampaignStateChips({ campaign: c, compact = false }: { campaign: Campaign; compact?: boolean }) {
  const followupsQueued = c.status_counts?.["followup_scheduled"] ?? 0;
  const live = c.status === "active";
  return (
    <>
      {live && c.connections_paused && (
        <Chip
          tone="warning"
          icon={PauseCircle}
          title="No new connection requests. Acceptances and follow-ups keep running."
        >
          Invites paused
        </Chip>
      )}
      {hasOwnWindow(c) && (
        <Chip icon={Clock} title={`Sends only inside this window (${c.send_timezone})`}>
          {fmtHour(c.send_start_hour!)}–{fmtHour(c.send_end_hour!)} {tzCity(c.send_timezone)}
        </Chip>
      )}
      {c.followup_enabled && followupsQueued > 0 && (
        <Chip tone="info" icon={MessageSquare} title="Follow-up messages waiting for their send time">
          {followupsQueued} follow-up{followupsQueued === 1 ? "" : "s"} queued
        </Chip>
      )}
      {!compact && c.followup_priority > 0 && (
        <Chip title="Gets the shared daily follow-up budget before other campaigns">Follow-ups first</Chip>
      )}
    </>
  );
}
