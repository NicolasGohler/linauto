"use client";

import { use, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  DndContext,
  closestCenter,
  PointerSensor,
  KeyboardSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { GripVertical } from "lucide-react";
import { CampaignActivityChart } from "@/components/stats/campaign-chart";
import {
  useCampaign,
  useCampaignStats,
  useAccount,
  useAccounts,
  useLeadLists,
  useAssignListToCampaign,
  useUnassignListFromCampaign,
  useReorderCampaignLists,
  useCloneCampaign,
} from "@/hooks/use-queries";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { LeadsTable } from "@/components/leads/leads-table";
import { CSVUpload } from "@/components/leads/csv-upload";
import { ActivityTimeline } from "@/components/activity-timeline";
import { Skeleton } from "@/components/ui/skeleton";
import { toast } from "sonner";
import { useQuery } from "@tanstack/react-query";
import { fetchAccountActivity } from "@/lib/api";
import { cn } from "@/lib/utils";
import { CampaignHeader } from "@/components/campaigns/campaign-header";
import { CampaignSettings } from "@/components/campaigns/campaign-settings";

type AssignedList = {
  id: string;
  name: string;
  total_leads: number;
  status_counts?: Record<string, number> | null;
};

function listInCampaignCount(counts: Record<string, number>): number {
  return (
    (counts["pending"] ?? 0) +
    (counts["scheduled"] ?? 0) +
    (counts["connection_requested"] ?? 0) +
    (counts["connected"] ?? 0) +
    (counts["followup_scheduled"] ?? 0) +
    (counts["followup_sent"] ?? 0) +
    (counts["completed"] ?? 0) +
    (counts["error"] ?? 0) +
    (counts["invalid"] ?? 0) +
    (counts["skipped"] ?? 0) +
    (counts["removed"] ?? 0) +
    (counts["withdrawn"] ?? 0)
  );
}

function isListDone(ll: AssignedList): boolean {
  const counts = ll.status_counts ?? {};
  const inCampaign = listInCampaignCount(counts);
  // A list is done when it has in-campaign leads but none are pending/scheduled.
  // Falls back to ll.total_leads > 0 for lists with no assignments yet.
  return (counts["pending"] ?? 0) === 0 && (counts["scheduled"] ?? 0) === 0 && (inCampaign > 0 || ll.total_leads > 0);
}

function SortableListRow({
  ll,
  idx,
  listsCount,
  onUnassign,
  isUnassigning,
}: {
  ll: AssignedList;
  idx: number;
  listsCount: number;
  onUnassign: () => void;
  isUnassigning: boolean;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: ll.id });

  const counts = ll.status_counts ?? {};
  const pending = counts["pending"] ?? 0;
  const scheduled = counts["scheduled"] ?? 0;
  const sent = counts["connection_requested"] ?? 0;
  const accepted = (counts["connected"] ?? 0) + (counts["followup_scheduled"] ?? 0) + (counts["followup_sent"] ?? 0) + (counts["completed"] ?? 0);
  const error = counts["error"] ?? 0;
  const invalid = counts["invalid"] ?? 0;
  const skipped = counts["skipped"] ?? 0;
  const removed = counts["removed"] ?? 0;
  const withdrawn = counts["withdrawn"] ?? 0;
  // Leads actually assigned to this campaign from this list.
  // Gap vs ll.total_leads = duplicates already present from another list — not missing data.
  const inCampaign = listInCampaignCount(counts);
  const total = inCampaign > 0 ? inCampaign : ll.total_leads;
  // skipped/error/invalid/removed/withdrawn are terminal states — count as "processed" for progress
  const other = error + invalid + skipped + removed + withdrawn;
  const done = sent + accepted + other;
  const donePct = total > 0 ? (done / total) * 100 : 0;
  const acceptedPct = total > 0 ? (accepted / total) * 100 : 0;
  const sentPct = total > 0 ? (sent / total) * 100 : 0;
  const otherPct = total > 0 ? (other / total) * 100 : 0;

  // Status: dispatching today > queued (has pending) > done > empty
  const isDispatching = scheduled > 0;
  const isQueued = pending > 0 && !isDispatching;
  const isDone = pending === 0 && scheduled === 0 && total > 0;

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={`flex items-center gap-3 rounded-md border px-3 py-2.5 text-sm transition-colors ${
        isDispatching
          ? "border-success-line bg-success-soft/50"
          : "border-border bg-background"
      } ${isDragging ? "opacity-50 shadow-lg" : ""}`}
    >
      {/* Drag handle */}
      {listsCount > 1 ? (
        <button
          type="button"
          className="shrink-0 cursor-grab active:cursor-grabbing text-muted-foreground hover:text-foreground touch-none"
          {...attributes}
          {...listeners}
        >
          <GripVertical className="h-4 w-4" />
        </button>
      ) : (
        <div className="w-4 shrink-0" />
      )}

      {/* Rank badge */}
      <span className="shrink-0 flex h-5 min-w-[22px] items-center justify-center rounded bg-muted px-1.5 text-[10px] font-semibold tabular-nums text-foreground">
        {idx + 1}
      </span>

      {/* Name + status */}
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2 flex-wrap">
          <Link
            href={`/lead-lists/${ll.id}`}
            className="font-medium hover:underline truncate"
          >
            {ll.name}
          </Link>
          {isDispatching && (
            <span className="shrink-0 inline-flex items-center gap-1 rounded-full bg-success-soft px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-success">
              <span className="h-1.5 w-1.5 rounded-full bg-success animate-pulse" />
              Active today
            </span>
          )}
          {isQueued && (
            <span className="shrink-0 rounded-full bg-info-soft px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-info">
              Queued
            </span>
          )}
          {isDone && (
            <span className="shrink-0 rounded-full bg-muted px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
              Done
            </span>
          )}
        </div>

        {/* Progress bar */}
        {total > 0 && (
          <div className="mt-1.5 flex items-center gap-2">
            <div className="flex h-1.5 flex-1 rounded-full bg-muted overflow-hidden">
              <div className="h-full bg-success transition-all" style={{ width: `${acceptedPct}%` }} />
              <div className="h-full bg-info transition-all" style={{ width: `${sentPct}%` }} />
              <div className="h-full bg-muted-foreground/25 transition-all" style={{ width: `${otherPct}%` }} />
            </div>
            <span className="shrink-0 text-[11px] tabular-nums text-muted-foreground">
              {Math.round(donePct)}%
            </span>
          </div>
        )}
      </div>

      {/* Counts */}
      <div className="shrink-0 text-right text-xs tabular-nums space-y-0.5 hidden sm:block">
        {(pending > 0 || scheduled > 0) && (
          <div className={scheduled > 0 ? "text-success font-medium" : "text-muted-foreground"}>
            {scheduled > 0 ? `${scheduled} sched` : `${pending} pending`}
          </div>
        )}
        <div className="text-muted-foreground">{total} in campaign</div>
      </div>

      {/* Unassign */}
      <Button
        size="sm"
        variant="ghost"
        disabled={isUnassigning}
        onClick={onUnassign}
        className="shrink-0 text-xs text-muted-foreground hover:text-destructive"
      >
        Unassign
      </Button>
    </div>
  );
}

/** One metric in the summary strip. */
function Metric({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: React.ReactNode;
  sub?: React.ReactNode;
  tone?: "danger" | "success" | "info";
}) {
  return (
    <div className="min-w-0 px-4 py-3.5 first:pl-5">
      <p className="truncate text-[11px] font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
      <p
        className={cn(
          "mt-1.5 text-2xl leading-none font-semibold tabular-nums tracking-display",
          tone === "danger" && "text-danger",
          tone === "success" && "text-success",
          tone === "info" && "text-info",
        )}
      >
        {value}
      </p>
      {sub && <p className="mt-1 truncate text-[11px] text-muted-foreground">{sub}</p>}
    </div>
  );
}

export default function CampaignDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const router = useRouter();
  const { data: campaign, isLoading } = useCampaign(id);
  const { data: campaignStats } = useCampaignStats(id); // summary.total_sent is always all-time
  const { data: account } = useAccount(campaign?.account_id ?? "", {
    enabled: !!campaign?.account_id,
  });
  const cloneCampaign = useCloneCampaign();
  const { data: allLists } = useLeadLists();
  const { data: allAccounts } = useAccounts();
  const assign = useAssignListToCampaign();
  const unassign = useUnassignListFromCampaign();
  const reorderLists = useReorderCampaignLists();
  const dndSensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  );
  const handleListDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const allAssigned = campaign?.assigned_lists ?? [];
    const activeLists = allAssigned.filter((l) => !isListDone(l));
    const doneLists = allAssigned.filter((l) => isListDone(l));
    const oldIndex = activeLists.findIndex((l) => l.id === active.id);
    const newIndex = activeLists.findIndex((l) => l.id === over.id);
    const reordered = arrayMove(activeLists, oldIndex, newIndex);
    reorderLists.mutate(
      { campaignId: id, orderedListIds: [...reordered, ...doneLists].map((l) => l.id) },
      { onError: (err) => toast.error(err.message) }
    );
  };

  // Clone dialog state
  const [cloneDialogOpen, setCloneDialogOpen] = useState(false);
  const [cloneName, setCloneName] = useState("");
  const [cloneAccountId, setCloneAccountId] = useState("");

  const [showDoneLists, setShowDoneLists] = useState(false);
  const [selectedList, setSelectedList] = useState("");

  const { data: activity } = useQuery({
    queryKey: ["campaign-activity", campaign?.account_id],
    queryFn: () => fetchAccountActivity(campaign!.account_id),
    enabled: !!campaign?.account_id,
  });

  // Include campaign-scoped entries plus account-scoped system entries
  // (e.g. ACCEPTANCE_CHECK_SUMMARY has no campaign_id but is relevant here).
  const campaignActivity =
    activity?.filter(
      (a) =>
        a.campaign_id === id ||
        a.action_type.toUpperCase() === "ACCEPTANCE_CHECK_SUMMARY",
    ) ?? [];

  if (isLoading) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-12 w-80" />
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (!campaign) {
    return <p className="text-muted-foreground">Campaign not found</p>;
  }

  const counts = campaign.status_counts ?? {};
  const totalLeads = Object.values(counts).reduce((a, b) => a + b, 0);
  const pending = (counts["pending"] ?? 0) + (counts["scheduled"] ?? 0);
  // total_sent from action_log (authoritative): counts all successful dispatches
  // regardless of current lead status (accepted, withdrawn, still pending, etc.)
  const sent = campaignStats?.summary.total_sent ?? (counts["connection_requested"] ?? 0);
  // "connected" includes all post-acceptance statuses, since leads move through them in order.
  const connected =
    (counts["connected"] ?? 0) +
    (counts["followup_scheduled"] ?? 0) +
    (counts["followup_sent"] ?? 0) +
    (counts["completed"] ?? 0);
  const followupsQueued = counts["followup_scheduled"] ?? 0;
  const messaged = (counts["followup_sent"] ?? 0) + (counts["completed"] ?? 0);
  const errors = counts["error"] ?? 0;
  const acceptRate = campaignStats?.summary.acceptance_rate ?? null;
  const continuous = campaign.account_dispatch_mode === "continuous";

  const assignedListIds = new Set((campaign.assigned_lists ?? []).map((l) => l.id));
  const availableLists = (allLists ?? []).filter((ll) => !assignedListIds.has(ll.id));

  return (
    <div>
      <CampaignHeader
        campaign={campaign}
        account={account}
        onClone={() => {
          setCloneName(`${campaign.name} (copy)`);
          setCloneAccountId(campaign.account_id);
          setCloneDialogOpen(true);
        }}
      />

      <div className="space-y-5">
        {/* Summary strip */}
        <div className="overflow-x-auto rounded-[14px] border border-border/80 bg-card shadow-soft">
          <div className={cn(
            "grid min-w-[720px] divide-x divide-border/70",
            continuous ? "grid-cols-8" : "grid-cols-7",
          )}>
            <Metric label="Leads" value={totalLeads.toLocaleString()} />
            <Metric
              label="Waiting"
              value={pending.toLocaleString()}
              sub={campaign.connections_paused && pending > 0 ? "invites paused" : "to invite"}
            />
            <Metric label="Invites sent" value={sent.toLocaleString()} />
            <Metric
              label="Accepted"
              value={connected.toLocaleString()}
              sub={acceptRate !== null ? `${acceptRate}% accept rate` : undefined}
              tone={connected > 0 ? "success" : undefined}
            />
            <Metric
              label="Follow-ups queued"
              value={followupsQueued}
              tone={followupsQueued > 0 ? "info" : undefined}
              sub={campaign.followup_enabled ? undefined : "follow-ups off"}
            />
            <Metric label="Messaged" value={messaged} />
            <Metric label="Errors" value={errors} tone={errors > 0 ? "danger" : undefined} />
            {continuous && (
              <Metric
                label="Invites today"
                value={campaign.connections_paused ? "0" : campaign.estimated_remaining_today ?? "–"}
                sub="expected"
              />
            )}
          </div>
        </div>

        <Tabs defaultValue="stats">
          <TabsList>
            <TabsTrigger value="stats">Stats</TabsTrigger>
            <TabsTrigger value="leads">Leads</TabsTrigger>
            <TabsTrigger value="lists">Lists</TabsTrigger>
            <TabsTrigger value="settings">Settings</TabsTrigger>
            <TabsTrigger value="activity">Activity</TabsTrigger>
          </TabsList>

          <TabsContent value="stats" className="mt-4 space-y-4">
            <Card>
              <CardContent className="pt-6">
                <CampaignActivityChart campaignId={id} totalLeads={totalLeads} />
              </CardContent>
            </Card>

            {/* Conversion Funnel */}
            {totalLeads > 0 && (() => {
              const sc = campaign.status_counts ?? {};
              const removed = sc["removed"] ?? 0;
              const imported = totalLeads - removed;
              const requested = (sc["connection_requested"] ?? 0) + (sc["connected"] ?? 0) + (sc["followup_scheduled"] ?? 0) + (sc["followup_sent"] ?? 0) + (sc["completed"] ?? 0);
              const connectedCount = (sc["connected"] ?? 0) + (sc["followup_scheduled"] ?? 0) + (sc["followup_sent"] ?? 0) + (sc["completed"] ?? 0);
              const followedUp = (sc["followup_sent"] ?? 0) + (sc["completed"] ?? 0);

              const funnelStages = [
                { label: "Imported", count: imported, base: imported },
                { label: "Requested", count: requested, base: imported },
                { label: "Connected", count: connectedCount, base: requested },
                { label: "Followed Up", count: followedUp, base: connectedCount },
              ];

              return (
                <Card>
                  <CardHeader>
                    <CardTitle>Conversion Funnel</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <div className="space-y-2">
                      {funnelStages.map((stage, i) => {
                        const pct = stage.base > 0 ? Math.round((stage.count / stage.base) * 100) : 0;
                        const barWidth = stage.base > 0 ? (stage.count / stage.base) * 100 : 0;
                        return (
                          <div key={stage.label} className="grid grid-cols-[100px_1fr_60px_48px] items-center gap-3">
                            <span className="text-xs text-muted-foreground text-right truncate">{stage.label}</span>
                            <div className="h-5 w-full rounded bg-muted overflow-hidden">
                              <div
                                className={`h-full rounded transition-all ${i === 0 ? "bg-neutral" : i === 1 ? "bg-info" : i === 2 ? "bg-success" : "bg-success"}`}
                                style={{ width: `${barWidth}%` }}
                              />
                            </div>
                            <span className="text-xs text-right tabular-nums">{stage.count.toLocaleString()}</span>
                            <span className={`text-xs text-right tabular-nums font-medium ${i === 0 ? "text-muted-foreground" : pct >= 40 ? "text-success" : pct >= 20 ? "text-warning" : "text-danger"}`}>
                              {i === 0 ? "100%" : `${pct}%`}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                    <p className="text-xs text-muted-foreground mt-3">Requested, Connected, and Followed Up percentages are relative to the previous stage.</p>
                  </CardContent>
                </Card>
              );
            })()}

            {(campaign.assigned_lists ?? []).length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle>List Performance</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-border text-left text-xs text-muted-foreground">
                          <th className="pb-2 font-medium">List</th>
                          <th className="pb-2 font-medium text-right">Leads</th>
                          <th className="pb-2 font-medium text-right">Sent</th>
                          <th className="pb-2 font-medium text-right">Connected</th>
                          <th className="pb-2 font-medium text-right">Accept Rate</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(campaign.assigned_lists ?? []).map((ll) => {
                          const sc = ll.status_counts ?? {};
                          const listConnected = (sc["connected"] ?? 0) + (sc["completed"] ?? 0) + (sc["followup_sent"] ?? 0) + (sc["followup_scheduled"] ?? 0);
                          const listSent = sc["connection_requested"] ?? 0;
                          const listWithdrawn = sc["withdrawn"] ?? 0;
                          const listProcessed = listConnected + listSent + listWithdrawn;
                          const listRate = listProcessed > 0 ? Math.round((listConnected / listProcessed) * 100) : null;
                          const listInCampaign = listInCampaignCount(sc);
                          return (
                            <tr key={ll.id} className="border-b border-border/50 last:border-0">
                              <td className="py-2 font-medium">{ll.name}</td>
                              <td className="py-2 text-right text-muted-foreground">{listInCampaign || ll.total_leads}</td>
                              <td className="py-2 text-right text-muted-foreground">{listSent + listConnected + listWithdrawn}</td>
                              <td className="py-2 text-right text-muted-foreground">{listConnected}</td>
                              <td className="py-2 text-right">
                                {listRate !== null ? (
                                  <span className={
                                    listRate >= 30 ? "text-success" :
                                    listRate >= 15 ? "text-warning" :
                                    "text-danger"
                                  }>
                                    {listRate}%
                                  </span>
                                ) : (
                                  <span className="text-muted-foreground">—</span>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </CardContent>
              </Card>
            )}
          </TabsContent>

          <TabsContent value="leads" className="space-y-4 mt-4">
            <CSVUpload campaignId={id} />
            <LeadsTable
              campaignId={id}
              timezone={account?.timezone}
              assignedLists={campaign.assigned_lists}
              campaignName={campaign.name}
            />
          </TabsContent>

          <TabsContent value="lists" className="mt-4">
            <Card>
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <CardTitle>Assigned Lists</CardTitle>
                  {(campaign.assigned_lists ?? []).length > 0 && (
                    <div className="flex items-center gap-3 text-xs text-muted-foreground">
                      <span className="flex items-center gap-1">
                        <span className="h-2 w-2 rounded-full bg-success" /> Connected
                      </span>
                      <span className="flex items-center gap-1">
                        <span className="h-2 w-2 rounded-full bg-info" /> Requested
                      </span>
                      <span className="flex items-center gap-1">
                        <span className="h-2 w-2 rounded-full bg-muted-foreground/30 border border-border" /> Remaining
                      </span>
                    </div>
                  )}
                </div>
                {(campaign.assigned_lists ?? []).length > 1 && (
                  <p className="text-xs text-muted-foreground mt-1">
                    Dispatched top-to-bottom. Daily budget fills from #1 first — drag to reorder.
                  </p>
                )}
              </CardHeader>
              <CardContent className="space-y-3">
                {(campaign.assigned_lists ?? []).length === 0 && (
                  <p className="text-sm text-muted-foreground">No lists assigned to this campaign.</p>
                )}
                {(campaign.assigned_lists ?? []).length > 0 && (() => {
                  const allAssigned = campaign.assigned_lists ?? [];
                  const activeLists = allAssigned.filter((l) => !isListDone(l));
                  const doneLists = allAssigned.filter((l) => isListDone(l));
                  return (
                    <>
                      <DndContext sensors={dndSensors} collisionDetection={closestCenter} onDragEnd={handleListDragEnd}>
                        <SortableContext items={activeLists.map((l) => l.id)} strategy={verticalListSortingStrategy}>
                          <div className="space-y-1.5">
                            {activeLists.map((ll, idx) => (
                              <SortableListRow
                                key={ll.id}
                                ll={ll}
                                idx={idx}
                                listsCount={activeLists.length}
                                isUnassigning={unassign.isPending}
                                onUnassign={() =>
                                  unassign.mutate(
                                    { listId: ll.id, campaignId: id },
                                    {
                                      onSuccess: (data) =>
                                        toast.success(`Unassigned — ${data.leads_removed} leads removed`),
                                      onError: (err) => toast.error(err.message),
                                    }
                                  )
                                }
                              />
                            ))}
                          </div>
                        </SortableContext>
                      </DndContext>

                      {doneLists.length > 0 && (
                        <div className="pt-1">
                          <button
                            type="button"
                            className="flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
                            onClick={() => setShowDoneLists((v) => !v)}
                          >
                            <svg
                              className={`h-3 w-3 transition-transform ${showDoneLists ? "rotate-90" : ""}`}
                              fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}
                            >
                              <path strokeLinecap="round" strokeLinejoin="round" d="M9 5l7 7-7 7" />
                            </svg>
                            {showDoneLists ? "Hide" : "Show"} {doneLists.length} done list{doneLists.length !== 1 ? "s" : ""}
                          </button>
                          {showDoneLists && (
                            <div className="mt-1.5 space-y-1.5">
                              {doneLists.map((ll, doneIdx) => {
                                const counts = ll.status_counts ?? {};
                                const accepted = (counts["connected"] ?? 0) + (counts["followup_scheduled"] ?? 0) + (counts["followup_sent"] ?? 0) + (counts["completed"] ?? 0);
                                const sent = counts["connection_requested"] ?? 0;
                                const err = (counts["error"] ?? 0) + (counts["invalid"] ?? 0) + (counts["skipped"] ?? 0);
                                const inCamp = listInCampaignCount(counts);
                                const total = inCamp > 0 ? inCamp : ll.total_leads;
                                const acceptedPct = total > 0 ? (accepted / total) * 100 : 0;
                                const sentPct = total > 0 ? (sent / total) * 100 : 0;
                                const donePct = total > 0 ? ((sent + accepted + err) / total) * 100 : 0;
                                const rank = activeLists.length + doneIdx + 1;
                                return (
                                  <div
                                    key={ll.id}
                                    className="flex items-center gap-3 rounded-md border border-border/50 bg-muted/20 px-3 py-2.5 text-sm opacity-60"
                                  >
                                    <div className="w-4 shrink-0" />
                                    <span className="shrink-0 flex h-5 min-w-[22px] items-center justify-center rounded bg-muted px-1.5 text-[10px] font-semibold tabular-nums text-foreground">
                                      {rank}
                                    </span>
                                    <div className="min-w-0 flex-1">
                                      <div className="flex items-center gap-2 flex-wrap">
                                        <Link href={`/lead-lists/${ll.id}`} className="font-medium hover:underline truncate">
                                          {ll.name}
                                        </Link>
                                        <span className="shrink-0 rounded-full bg-muted px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                                          Done
                                        </span>
                                      </div>
                                      {total > 0 && (
                                        <div className="mt-1.5 flex items-center gap-2">
                                          <div className="flex h-1.5 flex-1 rounded-full bg-muted overflow-hidden">
                                            <div className="h-full bg-success transition-all" style={{ width: `${acceptedPct}%` }} />
                                            <div className="h-full bg-info transition-all" style={{ width: `${sentPct}%` }} />
                                          </div>
                                          <span className="shrink-0 text-[11px] tabular-nums text-muted-foreground">
                                            {Math.round(donePct)}%
                                          </span>
                                        </div>
                                      )}
                                    </div>
                                    <div className="shrink-0 text-right text-xs tabular-nums space-y-0.5 hidden sm:block">
                                      <div className="text-muted-foreground">{total} in campaign</div>
                                    </div>
                                    <Button
                                      size="sm"
                                      variant="ghost"
                                      disabled={unassign.isPending}
                                      onClick={() =>
                                        unassign.mutate(
                                          { listId: ll.id, campaignId: id },
                                          {
                                            onSuccess: (data) => toast.success(`Unassigned — ${data.leads_removed} leads removed`),
                                            onError: (err) => toast.error(err.message),
                                          }
                                        )
                                      }
                                      className="shrink-0 text-xs text-muted-foreground hover:text-destructive"
                                    >
                                      Unassign
                                    </Button>
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      )}
                    </>
                  );
                })()}

                {availableLists.length > 0 && (
                  <div className="flex gap-2 pt-2">
                    <select
                      className="flex-1 rounded-md border border-border bg-background px-3 py-2 text-sm"
                      value={selectedList}
                      onChange={(e) => setSelectedList(e.target.value)}
                    >
                      <option value="">Select a list to assign...</option>
                      {availableLists.map((ll) => (
                        <option key={ll.id} value={ll.id}>
                          {ll.name} ({ll.total_leads} leads)
                        </option>
                      ))}
                    </select>
                    <Button
                      disabled={!selectedList || assign.isPending}
                      onClick={() => {
                        assign.mutate(
                          { listId: selectedList, campaignId: id },
                          {
                            onSuccess: (data) => {
                              toast.success(`Assigned — ${data.leads_added} leads added`);
                              setSelectedList("");
                            },
                            onError: (err) => toast.error(err.message),
                          }
                        );
                      }}
                    >
                      Assign
                    </Button>
                  </div>
                )}

                {availableLists.length === 0 && (campaign.assigned_lists ?? []).length === 0 && (
                  <p className="text-sm text-muted-foreground">
                    No lists available.{" "}
                    <Link href="/lead-lists" className="text-info hover:underline">
                      Create one
                    </Link>
                  </p>
                )}

                <p className="text-xs text-muted-foreground pt-1">
                  Assigning a list copies its leads into this campaign. Unassigning marks those leads as removed.
                </p>
              </CardContent>
            </Card>
          </TabsContent>

          {/* forceMount keeps unsaved edits when switching tabs */}
          <TabsContent value="settings" forceMount className="mt-4 data-[state=inactive]:hidden">
            <CampaignSettings key={campaign.id} campaign={campaign} />
          </TabsContent>

          <TabsContent value="activity" className="mt-4">
            <ActivityTimeline logs={campaignActivity} timezone={account?.timezone} />
          </TabsContent>
        </Tabs>
      </div>

      {/* Clone Campaign Dialog */}
      {cloneDialogOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60" onClick={() => setCloneDialogOpen(false)}>
          <div className="bg-background border border-border rounded-xl shadow-xl w-full max-w-md mx-4 p-6 space-y-4" onClick={(e) => e.stopPropagation()}>
            <h2 className="text-base font-semibold">Clone Campaign</h2>
            <p className="text-sm text-muted-foreground">Copy all message templates, filters, and list assignments to a new campaign.</p>
            <div className="space-y-3">
              <div>
                <label className="text-xs text-muted-foreground">New Campaign Name</label>
                <input
                  className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm outline-none focus:ring-1 focus:ring-ring"
                  value={cloneName}
                  onChange={(e) => setCloneName(e.target.value)}
                  autoFocus
                />
              </div>
              <div>
                <label className="text-xs text-muted-foreground">Assign to Account</label>
                <select
                  className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
                  value={cloneAccountId}
                  onChange={(e) => setCloneAccountId(e.target.value)}
                >
                  <option value="">Select an account...</option>
                  {(allAccounts ?? []).filter(a => !a.archived).map((a) => (
                    <option key={a.id} value={a.id}>{a.name}</option>
                  ))}
                </select>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button size="sm" variant="outline" onClick={() => setCloneDialogOpen(false)}>Cancel</Button>
              <Button
                size="sm"
                disabled={!cloneName.trim() || !cloneAccountId || cloneCampaign.isPending}
                onClick={() => {
                  cloneCampaign.mutate(
                    { id, name: cloneName.trim(), account_id: cloneAccountId },
                    {
                      onSuccess: (newCampaign) => {
                        toast.success("Campaign cloned");
                        setCloneDialogOpen(false);
                        router.push(`/campaigns/${newCampaign.id}`);
                      },
                      onError: (err) => toast.error(err.message),
                    }
                  );
                }}
              >
                {cloneCampaign.isPending ? "Cloning…" : "Clone"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
