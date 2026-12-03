"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import {
  MoreHorizontal, Pause, Play, Timer, RotateCcw, Copy, Archive, UserRound, AlertTriangle,
} from "lucide-react";
import {
  useActivateCampaign,
  usePauseCampaign,
  useTimedPauseCampaign,
  useResetLeads,
  useArchiveCampaign,
} from "@/hooks/use-queries";
import type { Account, Campaign } from "@/lib/types";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { StatusBadge } from "@/components/status-badge";
import { ResumeCampaignDialog, shouldOfferCatchup } from "@/components/resume-campaign-dialog";
import { CampaignStateChips, Chip } from "@/components/campaigns/campaign-chips";

function utc(iso: string) {
  return new Date(iso.endsWith("Z") ? iso : iso + "Z");
}

export function CampaignHeader({
  campaign,
  account,
  onClone,
}: {
  campaign: Campaign;
  account?: Account;
  onClone: () => void;
}) {
  const router = useRouter();
  const activate = useActivateCampaign();
  const pause = usePauseCampaign();
  const timedPause = useTimedPauseCampaign();
  const resetLeads = useResetLeads();
  const archive = useArchiveCampaign();
  const [resumeOpen, setResumeOpen] = useState(false);
  const c = campaign;
  const errors = c.status_counts?.["error"] ?? 0;
  const canActivate = c.status === "draft" || c.status === "paused";
  const accountPaused = account?.paused_until && utc(account.paused_until) > new Date();

  return (
    <div className="sticky top-0 z-30 -mx-6 mb-5 border-b border-border/70 bg-background/90 px-6 py-3 backdrop-blur">
      <div className="flex items-center justify-between gap-4">
        <div className="min-w-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <h1 className="truncate text-xl font-semibold tracking-tight">{c.name}</h1>
            <StatusBadge status={c.status} />
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-1.5">
            {account && (
              <Link
                href={`/accounts/${c.account_id}`}
                className="mr-1 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
              >
                <UserRound className="size-3" />
                {account.name}
              </Link>
            )}
            {c.account_status === "cookie_expired" && (
              <Chip tone="warning" icon={AlertTriangle}>Session expired</Chip>
            )}
            {accountPaused && (
              <Chip tone="warning" icon={AlertTriangle} title="Weekly limit reached">
                Account paused until{" "}
                {utc(account!.paused_until!).toLocaleString(undefined, {
                  timeZone: account!.timezone ?? undefined,
                  weekday: "short", hour: "2-digit", minute: "2-digit",
                })}
              </Chip>
            )}
            <CampaignStateChips campaign={c} />
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {canActivate ? (
            <Button
              size="sm"
              onClick={() => {
                if (c.status === "paused" && shouldOfferCatchup(c)) setResumeOpen(true);
                else activate.mutate(c.id, { onSuccess: () => toast.success("Campaign activated") });
              }}
              disabled={activate.isPending}
            >
              <Play className="size-3.5" />
              Activate
            </Button>
          ) : c.status === "active" ? (
            <Button
              size="sm"
              variant="outline"
              onClick={() => pause.mutate(c.id, { onSuccess: () => toast.success("Campaign paused") })}
              disabled={pause.isPending}
            >
              <Pause className="size-3.5" />
              Pause
            </Button>
          ) : null}

          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button size="sm" variant="outline" className="px-2" aria-label="More actions">
                <MoreHorizontal className="size-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-52">
              {c.status === "active" && (
                <DropdownMenuItem
                  onSelect={() =>
                    timedPause.mutate(
                      { id: c.id, minutes: 60 },
                      { onSuccess: () => toast.success("Paused for 1 hour, then resumes on its own") },
                    )
                  }
                >
                  <Timer />
                  Pause for 1 hour
                </DropdownMenuItem>
              )}
              <DropdownMenuItem
                disabled={errors === 0 || resetLeads.isPending}
                onSelect={() => {
                  if (!confirm(`Retry ${errors} lead${errors === 1 ? "" : "s"} in error? They go back to the queue.`)) return;
                  resetLeads.mutate(c.id, {
                    onSuccess: (data) => toast.success(`Reset ${data.reset_count} leads`),
                  });
                }}
              >
                <RotateCcw />
                Retry errors{errors > 0 ? ` (${errors})` : ""}
              </DropdownMenuItem>
              <DropdownMenuItem onSelect={onClone}>
                <Copy />
                Clone campaign
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                variant="destructive"
                disabled={archive.isPending}
                onSelect={() => {
                  if (!confirm("Archive this campaign? It will be paused and hidden from the main view.")) return;
                  archive.mutate(c.id, {
                    onSuccess: () => {
                      toast.success("Campaign archived");
                      router.push("/campaigns");
                    },
                    onError: (err) => toast.error(err.message),
                  });
                }}
              >
                <Archive />
                Archive
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
      <ResumeCampaignDialog campaign={c} open={resumeOpen} onOpenChange={setResumeOpen} />
    </div>
  );
}
