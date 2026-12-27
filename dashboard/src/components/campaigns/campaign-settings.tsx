"use client";

import { useMemo, useRef, useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import { useLeads, useUpdateCampaign } from "@/hooks/use-queries";
import { replanAccount } from "@/lib/api";
import type { Campaign } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import {
  MessageTemplateEditor,
  VariableChips,
  BlankVariableHint,
  type MessageTemplateEditorHandle,
} from "@/components/message-template-editor";
import { fmtHour } from "@/components/campaigns/campaign-chips";

type EditorKey = "conn" | "m1" | "m2" | "m3";
const EDITOR_LABELS: Record<EditorKey, string> = {
  conn: "connection note", m1: "message 1", m2: "message 2", m3: "message 3",
};

const FALLBACK_TIMEZONES = [
  "Europe/Paris", "Europe/Berlin", "Europe/London", "America/New_York",
  "America/Toronto", "America/Los_Angeles", "Asia/Dubai", "Asia/Singapore",
];

function allTimezones(): string[] {
  const fn = (Intl as unknown as { supportedValuesOf?: (k: string) => string[] }).supportedValuesOf;
  try {
    return fn ? fn("timeZone") : FALLBACK_TIMEZONES;
  } catch {
    return FALLBACK_TIMEZONES;
  }
}

function fmtHours(h: number) {
  return h < 1 ? `${Math.round(h * 60)}m` : `${Math.round(h * 10) / 10}h`;
}

/** Whole number inside [min, max]; blank or invalid input falls back. */
function clampInt(value: string, min: number, max: number, fallback: number) {
  const n = Math.round(Number(value));
  return value.trim() === "" || !Number.isFinite(n) ? fallback : Math.min(max, Math.max(min, n));
}

// ── Layout primitives ────────────────────────────────────────────────────────

function Section({
  title,
  description,
  action,
  children,
  className,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("rounded-[14px] border border-border/80 bg-card shadow-soft", className)}>
      <header className="flex items-start justify-between gap-4 px-5 pt-4 pb-3">
        <div>
          <h3 className="text-sm font-semibold">{title}</h3>
          {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
        </div>
        {action}
      </header>
      <div className="px-5 pb-5">{children}</div>
    </section>
  );
}

/** One setting: label + hint on the left, control on the right. */
function Row({
  label,
  hint,
  control,
  children,
  htmlFor,
}: {
  label: React.ReactNode;
  hint?: React.ReactNode;
  control?: React.ReactNode;
  children?: React.ReactNode;
  htmlFor?: string;
}) {
  return (
    <div className="py-3 first:pt-0 last:pb-0 border-b border-border/60 last:border-0">
      <div className="flex items-start justify-between gap-4">
        <label htmlFor={htmlFor} className="min-w-0">
          <span className="block text-sm">{label}</span>
          {hint && <span className="mt-0.5 block text-xs text-muted-foreground">{hint}</span>}
        </label>
        {control && <div className="shrink-0 pt-0.5">{control}</div>}
      </div>
      {children && <div className="mt-2.5">{children}</div>}
    </div>
  );
}

function Segmented<T extends string | number>({
  value,
  options,
  onChange,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <div className="inline-flex rounded-lg border border-border bg-muted/60 p-0.5">
      {options.map((o) => (
        <button
          key={String(o.value)}
          type="button"
          onClick={() => onChange(o.value)}
          className={cn(
            "rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
            o.value === value
              ? "bg-card text-foreground shadow-sm"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

const selectCls =
  "h-8 rounded-md border border-border bg-background px-2 text-sm outline-none focus:ring-1 focus:ring-ring disabled:opacity-50";

/** Timeline connector row between sequence steps. */
function SeqWait({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative pl-8 py-2.5 text-xs text-muted-foreground flex flex-wrap items-center gap-2">
      <span className="absolute left-[9px] top-0 bottom-0 w-px bg-border" />
      {children}
    </div>
  );
}

/** Numbered sequence step with its message editor. */
function SeqStep({ n, label, children }: { n: number; label: string; children: React.ReactNode }) {
  return (
    <div className="relative pl-8">
      <span className="absolute left-0 top-0 flex size-5 items-center justify-center rounded-full bg-primary text-primary-foreground text-[10px] font-semibold">
        {n}
      </span>
      <p className="mb-1.5 text-xs font-medium text-muted-foreground leading-5">{label}</p>
      {children}
    </div>
  );
}

// ── Settings ─────────────────────────────────────────────────────────────────

export function CampaignSettings({ campaign }: { campaign: Campaign }) {
  const updateCampaign = useUpdateCampaign(campaign.id);
  const { data: leadSample } = useLeads(campaign.id, { per_page: 200 });
  const c = campaign;

  // Form state, seeded from the campaign. `reset()` puts it back.
  const init = () => ({
    name: c.name,
    connMsg: c.connection_message_template ?? "",
    noPhoto: c.filter_no_photo,
    minConnOn: c.filter_min_connections != null,
    minConn: String(c.filter_min_connections ?? 100),
    openToWork: c.filter_exclude_open_to_work,
    inactiveOn: c.filter_max_inactive_days != null,
    inactiveDays: String(c.filter_max_inactive_days ?? 90),
    thirdOff: c.filter_exclude_third_degree ?? false,
    retryOn: c.third_degree_retry_days != null,
    retryDays: String(c.third_degree_retry_days ?? 45),
    retryMax: String(c.third_degree_retry_max ?? 2),
    retryDaily: String(c.third_degree_retry_daily ?? 5),
    followupOn: c.followup_enabled,
    delayHours: String(c.followup_delay_hours),
    m1: c.followup_message_1 ?? "",
    m2: c.followup_message_2 ?? "",
    m3: c.followup_message_3 ?? "",
    step2: String(c.followup_step2_delay_hours ?? 0),
    weekends: c.weekend_enabled,
    invitesOn: !c.connections_paused,
    ownWindow: !!c.send_timezone && c.send_start_hour != null && c.send_end_hour != null,
    winTz: c.send_timezone ?? c.account_timezone ?? "Europe/Paris",
    winStart: c.send_start_hour ?? 9,
    winEnd: c.send_end_hour ?? 18,
    priority: c.followup_priority ?? 0,
  });
  const [f, setF] = useState(init);
  const set = <K extends keyof ReturnType<typeof init>>(k: K, v: ReturnType<typeof init>[K]) =>
    setF((prev) => ({ ...prev, [k]: v }));
  const reset = () => setF(init());

  // Shared variable bar inserts into whichever message field was focused last.
  const connRef = useRef<MessageTemplateEditorHandle>(null);
  const m1Ref = useRef<MessageTemplateEditorHandle>(null);
  const m2Ref = useRef<MessageTemplateEditorHandle>(null);
  const m3Ref = useRef<MessageTemplateEditorHandle>(null);
  function insertIntoActiveEditor(token: string) {
    const target = { conn: connRef, m1: m1Ref, m2: m2Ref, m3: m3Ref }[activeEditor];
    target.current?.insertToken(token);
  }
  const [activeEditor, setActiveEditor] = useState<EditorKey>("m1");

  const timezones = useMemo(() => allTimezones(), []);

  // Per-variable fill rates from a lead sample (0–1).
  const { fillRates, customVariables, customVariableExamples } = useMemo(() => {
    const DEAD = new Set(["skipped", "removed", "invalid", "error", "withdrawn"]);
    const all = leadSample?.items ?? [];
    const live = all.filter((l) => !DEAD.has(String(l.status).toLowerCase()));
    const leads = live.length > 0 ? live : all;
    if (leads.length === 0)
      return { fillRates: undefined, customVariables: [] as string[], customVariableExamples: {} as Record<string, string> };
    const total = leads.length;
    const FIELD_MAP: Record<string, "first_name" | "last_name" | "company" | "title"> = {
      first_name: "first_name", firstname: "first_name",
      last_name: "last_name", lastname: "last_name",
      company: "company", title: "title",
    };
    const rates: Record<string, number> = {};
    for (const [token, field] of Object.entries(FIELD_MAP)) {
      rates[token] = leads.filter((l) => l[field] != null && l[field] !== "").length / total;
    }
    const extraKeys = new Set<string>();
    for (const lead of leads) {
      if (lead.extra_data) for (const k of Object.keys(lead.extra_data)) extraKeys.add(k.toLowerCase());
    }
    const examples: Record<string, string> = {};
    for (const key of extraKeys) {
      const filled = leads.filter(
        (l) => l.extra_data && key in l.extra_data && l.extra_data[key] != null && l.extra_data[key] !== "",
      );
      rates[key] = filled.length / total;
      if (filled[0]?.extra_data) examples[key] = String(filled[0].extra_data[key]);
    }
    const standard = new Set(Object.keys(FIELD_MAP));
    return {
      fillRates: rates,
      customVariables: [...extraKeys].filter((k) => !standard.has(k)),
      customVariableExamples: examples,
    };
  }, [leadSample]);

  const windowError = f.ownWindow && f.winStart >= f.winEnd ? "Start must be before end" : null;

  // Diff against the saved campaign; this is both the dirty check and the PUT body.
  const changes = useMemo(() => {
    const d: Record<string, unknown> = {};
    if (f.name.trim() !== c.name) d.name = f.name.trim();
    if (f.connMsg !== (c.connection_message_template ?? "")) d.connection_message_template = f.connMsg || null;
    if (f.noPhoto !== c.filter_no_photo) d.filter_no_photo = f.noPhoto;
    const minConn = f.minConnOn ? Math.max(0, Number(f.minConn) || 0) : null;
    if (minConn !== (c.filter_min_connections ?? null)) d.filter_min_connections = minConn;
    if (f.openToWork !== c.filter_exclude_open_to_work) d.filter_exclude_open_to_work = f.openToWork;
    const inactive = f.inactiveOn ? Math.max(1, Number(f.inactiveDays) || 90) : null;
    if (inactive !== (c.filter_max_inactive_days ?? null)) d.filter_max_inactive_days = inactive;
    if (f.thirdOff !== (c.filter_exclude_third_degree ?? false)) d.filter_exclude_third_degree = f.thirdOff;
    const retryDays = f.retryOn ? clampInt(f.retryDays, 1, 365, 45) : null;
    if (retryDays !== (c.third_degree_retry_days ?? null)) d.third_degree_retry_days = retryDays;
    const retryMax = clampInt(f.retryMax, 1, 10, 2);
    if (retryMax !== (c.third_degree_retry_max ?? 2)) d.third_degree_retry_max = retryMax;
    const retryDaily = clampInt(f.retryDaily, 1, 50, 5);
    if (retryDaily !== (c.third_degree_retry_daily ?? 5)) d.third_degree_retry_daily = retryDaily;
    if (f.followupOn !== c.followup_enabled) d.followup_enabled = f.followupOn;
    const delay = Number(f.delayHours) || 0;
    if (delay !== c.followup_delay_hours) d.followup_delay_hours = delay;
    if (f.m1 !== (c.followup_message_1 ?? "")) d.followup_message_1 = f.m1 || null;
    if (f.m2 !== (c.followup_message_2 ?? "")) d.followup_message_2 = f.m2 || null;
    if (f.m3 !== (c.followup_message_3 ?? "")) d.followup_message_3 = f.m3 || null;
    const step2 = Number(f.step2) || 0;
    if (step2 !== (c.followup_step2_delay_hours ?? 0)) d.followup_step2_delay_hours = step2;
    if (f.weekends !== c.weekend_enabled) d.weekend_enabled = f.weekends;
    if (!f.invitesOn !== c.connections_paused) d.connections_paused = !f.invitesOn;
    if (f.priority !== (c.followup_priority ?? 0)) d.followup_priority = f.priority;
    const hadWindow = !!c.send_timezone && c.send_start_hour != null && c.send_end_hour != null;
    if (f.ownWindow) {
      if (!hadWindow || f.winTz !== c.send_timezone || f.winStart !== c.send_start_hour || f.winEnd !== c.send_end_hour) {
        d.send_timezone = f.winTz;
        d.send_start_hour = f.winStart;
        d.send_end_hour = f.winEnd;
      }
    } else if (hadWindow) {
      d.send_timezone = null;
      d.send_start_hour = null;
      d.send_end_hour = null;
    }
    return d;
  }, [f, c]);

  const changeCount = Object.keys(changes).filter((k) => !["send_start_hour", "send_end_hour"].includes(k)).length;

  function save() {
    if (changeCount === 0) return;
    if (windowError) {
      toast.error(`Send window: ${windowError.toLowerCase()}`);
      return;
    }
    if (!f.name.trim()) {
      toast.error("Campaign name can't be empty");
      return;
    }
    if (fillRates) {
      const zeroVars = new Set<string>();
      for (const tmpl of [f.connMsg, f.m1, f.m2, f.m3].filter(Boolean)) {
        for (const m of tmpl.matchAll(/\{\{(\w+)\}\}/g)) {
          if (fillRates[m[1].toLowerCase()] === 0) zeroVars.add(m[1].toLowerCase());
        }
      }
      if (zeroVars.size > 0) {
        toast.warning(
          `${[...zeroVars].map((v) => `{{${v}}}`).join(", ")} ${zeroVars.size === 1 ? "has" : "have"} no data for any lead, so it will always be empty.`,
        );
      }
    }
    // Re-planning queues a connection request right away, so only do it when
    // something that affects how invites are written or filtered changed.
    const affectsConnections = [
      "connection_message_template", "filter_no_photo", "filter_min_connections",
      "filter_exclude_open_to_work", "weekend_enabled",
    ].some((k) => k in changes);
    updateCampaign.mutate(changes as Partial<Campaign>, {
      onSuccess: () => {
        toast.success("Campaign settings saved");
        if (affectsConnections && !c.connections_paused && changes.connections_paused !== true) {
          replanAccount(c.account_id)
            .then(() => toast.success("Schedule regenerated (1 lead queued immediately)"))
            .catch(() => {});
        }
      },
      onError: (err) => toast.error(err.message),
    });
  }

  const seqOff = !f.followupOn;
  const seqBase = Number(f.delayHours) || 0;
  const seqStep2 = Number(f.step2) || 0;
  const priorityLevel = f.priority > 0 ? 1 : f.priority < 0 ? -1 : 0;
  const editorProps = {
    hideChips: true,
    hideHint: true,
    fillRates,
    customVariables,
    customVariableExamples,
  };

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] items-start">
        {/* ── Left column: how the campaign runs ── */}
        <div className="space-y-4">
          <Section title="General">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label className="text-xs text-muted-foreground" htmlFor="campaignName">Name</label>
                <Input id="campaignName" value={f.name} onChange={(e) => set("name", e.target.value)} />
              </div>
              <div className="space-y-1.5">
                <p className="text-xs text-muted-foreground">LinkedIn account</p>
                <Link
                  href={`/accounts/${c.account_id}`}
                  className="flex h-9 items-center text-sm hover:underline"
                >
                  {c.account_name ?? c.account_id}
                </Link>
              </div>
            </div>
          </Section>

          <Section title="Sending">
            <Row
              htmlFor="invitesOn"
              label="Send connection requests"
              hint={
                f.invitesOn
                  ? "New invites go out to pending leads."
                  : "Invites are paused. Acceptances and follow-ups keep running."
              }
              control={<Switch id="invitesOn" checked={f.invitesOn} onCheckedChange={(v) => set("invitesOn", v)} />}
            />
            <Row
              label="Send window"
              hint={
                f.ownWindow
                  ? "Invites and follow-ups only go out inside these hours."
                  : "Uses the LinkedIn account's working hours."
              }
              control={
                <Segmented
                  value={f.ownWindow ? "own" : "account"}
                  options={[
                    { value: "account", label: "Account hours" },
                    { value: "own", label: "Custom" },
                  ]}
                  onChange={(v) => set("ownWindow", v === "own")}
                />
              }
            >
              {f.ownWindow && (
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <select
                    aria-label="Start hour"
                    className={selectCls}
                    value={f.winStart}
                    onChange={(e) => set("winStart", Number(e.target.value))}
                  >
                    {Array.from({ length: 23 }, (_, h) => (
                      <option key={h} value={h}>{fmtHour(h)}</option>
                    ))}
                  </select>
                  <span className="text-muted-foreground">to</span>
                  <select
                    aria-label="End hour"
                    className={selectCls}
                    value={f.winEnd}
                    onChange={(e) => set("winEnd", Number(e.target.value))}
                  >
                    {Array.from({ length: 23 }, (_, i) => i + 1).map((h) => (
                      <option key={h} value={h}>{fmtHour(h)}</option>
                    ))}
                  </select>
                  <select
                    aria-label="Timezone"
                    className={cn(selectCls, "min-w-0 flex-1")}
                    value={f.winTz}
                    onChange={(e) => set("winTz", e.target.value)}
                  >
                    {(timezones.includes(f.winTz) ? timezones : [f.winTz, ...timezones]).map((tz) => (
                      <option key={tz} value={tz}>{tz.replace(/_/g, " ")}</option>
                    ))}
                  </select>
                  {windowError && <p className="w-full text-xs text-danger">{windowError}</p>}
                </div>
              )}
            </Row>
            <Row
              htmlFor="weekends"
              label="Send on weekends"
              control={<Switch id="weekends" checked={f.weekends} onCheckedChange={(v) => set("weekends", v)} />}
            />
            <Row
              label="Follow-up priority"
              hint="When campaigns on this account share the daily message cap, higher goes first."
              control={
                <Segmented
                  value={priorityLevel}
                  options={[
                    { value: -1, label: "Low" },
                    { value: 0, label: "Normal" },
                    { value: 1, label: "High" },
                  ]}
                  onChange={(v) => {
                    // Keep a custom saved value (e.g. 5) when its level is re-picked.
                    const saved = c.followup_priority ?? 0;
                    const savedLevel = saved > 0 ? 1 : saved < 0 ? -1 : 0;
                    set("priority", v === savedLevel ? saved : v);
                  }}
                />
              }
            />
          </Section>

          <Section title="Profile filters" description="Checked on the profile right before an invite. Uncertain checks let the lead through.">
            <Row
              htmlFor="noPhoto"
              label="Skip profiles without a photo"
              control={<Switch id="noPhoto" checked={f.noPhoto} onCheckedChange={(v) => set("noPhoto", v)} />}
            />
            <Row
              htmlFor="otw"
              label={<>Skip &ldquo;Open to Work&rdquo; profiles</>}
              control={<Switch id="otw" checked={f.openToWork} onCheckedChange={(v) => set("openToWork", v)} />}
            />
            <Row
              htmlFor="minConn"
              label="Skip small networks"
              hint={
                f.minConnOn ? (
                  <span className="inline-flex items-center gap-1.5">
                    Fewer than
                    <Input
                      type="number"
                      min="0"
                      value={f.minConn}
                      onChange={(e) => set("minConn", e.target.value)}
                      className="h-7 w-20 text-xs"
                    />
                    connections
                  </span>
                ) : undefined
              }
              control={<Switch id="minConn" checked={f.minConnOn} onCheckedChange={(v) => set("minConnOn", v)} />}
            />
            <Row
              htmlFor="inactive"
              label="Skip inactive profiles"
              hint={
                f.inactiveOn ? (
                  <span className="inline-flex items-center gap-1.5">
                    No post or comment in the last
                    <Input
                      type="number"
                      min="1"
                      value={f.inactiveDays}
                      onChange={(e) => set("inactiveDays", e.target.value)}
                      className="h-7 w-20 text-xs"
                    />
                    days
                  </span>
                ) : undefined
              }
              control={<Switch id="inactive" checked={f.inactiveOn} onCheckedChange={(v) => set("inactiveOn", v)} />}
            />
            <Row
              htmlFor="thirdOff"
              label="Skip 3rd-degree profiles"
              hint="Only invite people who share a connection with this account."
              control={<Switch id="thirdOff" checked={f.thirdOff} onCheckedChange={(v) => set("thirdOff", v)} />}
            />
            {f.thirdOff && (
              <Row
                htmlFor="retryOn"
                label="Try 3rd-degree skips again later"
                hint={
                  f.retryOn
                    ? "They get an invite if they are 2nd-degree by then and pass the other filters. New people always go first."
                    : "Off: they stay skipped."
                }
                control={<Switch id="retryOn" checked={f.retryOn} onCheckedChange={(v) => set("retryOn", v)} />}
              >
                {f.retryOn && (
                  <div className="grid grid-cols-3 gap-2">
                    {(
                      [
                        ["retryDays", "Wait (days)", 365],
                        ["retryMax", "Max retries", 10],
                        ["retryDaily", "Max per day", 50],
                      ] as const
                    ).map(([key, label, max]) => (
                      <div key={key} className="space-y-1">
                        <label htmlFor={key} className="block text-xs text-muted-foreground">{label}</label>
                        <Input
                          id={key}
                          type="number"
                          min="1"
                          max={max}
                          value={f[key]}
                          onChange={(e) => set(key, e.target.value)}
                          className="h-7 text-xs"
                        />
                      </div>
                    ))}
                  </div>
                )}
              </Row>
            )}
          </Section>
        </div>

        {/* ── Right column: what gets sent ── */}
        <div className="space-y-4">
          <div className="rounded-[14px] border border-border/80 bg-card px-4 py-3 space-y-1.5 shadow-soft">
            <VariableChips
              label={`Insert into ${EDITOR_LABELS[activeEditor]}:`}
              onInsert={insertIntoActiveEditor}
              customVariables={customVariables}
              fillRates={fillRates}
              usedText={[f.connMsg, f.m1, f.m2, f.m3].join(" ")}
            />
            <BlankVariableHint />
          </div>

          <Section title="Connection note" description="Optional. Leave blank to send the invite without a note.">
            <MessageTemplateEditor
              ref={connRef}
              onFocus={() => setActiveEditor("conn")}
              {...editorProps}
              value={f.connMsg}
              onChange={(v) => set("connMsg", v)}
              placeholder="Hi {{first_name}}, I came across your profile and would love to connect."
              minHeight={84}
              showCharLimit
            />
          </Section>

          <Section
            title="Follow-up sequence"
            description="Sent after the invite is accepted. Stops as soon as they reply."
            action={
              <div className="flex items-center gap-2">
                <span className="text-xs text-muted-foreground">{f.followupOn ? "On" : "Off"}</span>
                <Switch checked={f.followupOn} onCheckedChange={(v) => set("followupOn", v)} aria-label="Follow-ups on" />
              </div>
            }
          >
            <div className={cn("transition-opacity", seqOff && "opacity-55")}>
              <div className="relative pl-8 text-sm font-medium leading-5">
                <span className="absolute left-[5px] top-1.5 size-2.5 rounded-full border-2 border-muted-foreground bg-card" />
                Connection accepted
              </div>
              <SeqWait>
                Wait
                <Input
                  type="number"
                  min="0"
                  value={f.delayHours}
                  onChange={(e) => set("delayHours", e.target.value)}
                  disabled={seqOff}
                  className="h-7 w-16 text-xs"
                />
                hours
                {seqBase > 0 && (
                  <span className="text-muted-foreground/80">
                    · randomized per lead, {fmtHours(seqBase * 0.75)} to {fmtHours(seqBase * 1.75)}
                  </span>
                )}
              </SeqWait>
              <SeqStep n={1} label="Message 1">
                <MessageTemplateEditor
                  ref={m1Ref}
                  onFocus={() => setActiveEditor("m1")}
                  {...editorProps}
                  value={f.m1}
                  onChange={(v) => set("m1", v)}
                  placeholder="Hi {{first_name}}, thanks for connecting!"
                  disabled={seqOff}
                  minHeight={72}
                />
              </SeqStep>
              <SeqWait>
                Wait
                <Input
                  type="number"
                  min="0"
                  step="0.5"
                  value={f.step2}
                  onChange={(e) => set("step2", e.target.value)}
                  disabled={seqOff || !f.m2}
                  className="h-7 w-16 text-xs"
                />
                hours
                <span className="text-muted-foreground/80">
                  {seqStep2 > 0
                    ? `· randomized, ${fmtHours(seqStep2 * 0.8)} to ${fmtHours(seqStep2 * 1.3)}; skipped if they reply first`
                    : "· 0 sends it right after message 1"}
                </span>
              </SeqWait>
              <SeqStep n={2} label="Message 2 (optional)">
                <MessageTemplateEditor
                  ref={m2Ref}
                  onFocus={() => setActiveEditor("m2")}
                  {...editorProps}
                  value={f.m2}
                  onChange={(v) => set("m2", v)}
                  placeholder="Optional"
                  disabled={seqOff || !f.m1}
                  minHeight={72}
                />
              </SeqStep>
              <SeqWait>A few seconds later</SeqWait>
              <SeqStep n={3} label="Message 3 (optional)">
                <MessageTemplateEditor
                  ref={m3Ref}
                  onFocus={() => setActiveEditor("m3")}
                  {...editorProps}
                  value={f.m3}
                  onChange={(v) => set("m3", v)}
                  placeholder="Optional"
                  disabled={seqOff || !f.m2}
                  minHeight={72}
                />
              </SeqStep>
              <p className="pl-8 pt-3 text-xs text-muted-foreground">
                A message that would have an empty variable is not sent, and the sequence stops there.
              </p>
            </div>
          </Section>
        </div>
      </div>

      {/* Unsaved-changes bar: only shown when something differs from the saved campaign */}
      <div
        className={cn(
          "sticky bottom-4 z-20 transition-all duration-200",
          changeCount > 0 ? "translate-y-0 opacity-100" : "pointer-events-none translate-y-3 opacity-0",
        )}
        aria-hidden={changeCount === 0}
      >
        <div className="mx-auto flex max-w-xl items-center justify-between gap-3 rounded-full border border-border bg-popover/95 py-2 pl-5 pr-2 shadow-float backdrop-blur">
          <span className="text-sm">
            <span className="mr-2 inline-block size-2 rounded-full bg-warning align-middle" />
            {changeCount} unsaved change{changeCount === 1 ? "" : "s"}
          </span>
          <div className="flex gap-2">
            <Button size="sm" variant="ghost" onClick={reset} disabled={updateCampaign.isPending}>
              Discard
            </Button>
            <Button size="sm" onClick={save} disabled={updateCampaign.isPending || !!windowError} className="rounded-full px-4">
              {updateCampaign.isPending ? "Saving…" : "Save changes"}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
