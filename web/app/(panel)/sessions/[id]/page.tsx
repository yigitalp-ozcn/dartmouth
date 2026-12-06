"use client";
import { use, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, Clock, Megaphone, VideoOff, Target } from "lucide-react";
import { PageFrame } from "@/components/page-frame";
import { EmptyState, ErrorState, CardSkeleton } from "@/components/states";
import { DeviceIcon, Pill, SessionBadges } from "@/components/sessions/labels";
import { RecordingPlayer, isPlayable, type PlayerHandle } from "@/components/sessions/player";
import { Timeline } from "@/components/sessions/timeline";
import { FrustrationPanel } from "@/components/sessions/frustration";
import { QualityPanel } from "@/components/sessions/quality";
import { MomentsStrip, nextSkip } from "@/components/sessions/moments-strip";
import { SessionSummaryCard } from "@/components/sessions/summary-card";
import { useRecording, useSession } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { PAGES, T, UI, UI2 } from "@/lib/copy";
import { browserLabel, dateTime, deviceLabel, duration, osLabel, sourceLabel } from "@/lib/format";

export default function SessionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const f = useFilters();
  const sp = useSearchParams();
  const t = sp.get("t");
  const initialMs = t && !Number.isNaN(Number(t)) ? Number(t) : undefined;
  const s = useSession(id);
  const rec = useRecording(id, !!s.data?.has_recording);
  const player = useRef<PlayerHandle>(null);
  const [cur, setCur] = useState(0);
  const [onlyMoments, setOnlyMoments] = useState(false);
  const lastT = useRef(0);
  const startedAt = useMemo(() => (s.data ? new Date(s.data.started_at).getTime() : 0), [s.data]);
  const d = s.data;
  const playable = isPlayable(rec.data?.events);
  const moments = useMemo(() => d?.moments ?? [], [d]);
  // "Sadece önemli anlar": while playing (time moves forward in small steps) jump over the gaps between markers
  const onTime = (ms: number) => {
    const prev = lastT.current;
    lastT.current = ms;
    setCur(ms);
    if (!onlyMoments || ms < prev || ms - prev > 1500) return;
    const to = nextSkip(moments, ms);
    if (to != null) player.current?.seek(to);
  };

  const notFound = s.isError;
  return (
    <PageFrame routeKey="/sessions/[id]" title={d ? `${d.utm_campaign ?? d.ad_id ?? "Oturum"} · ${dateTime(d.started_at)}` : undefined}
      description={d ? `${deviceLabel(d.device)} · ${browserLabel(d.browser)} · ${d.landing_path}` : undefined}
      actions={<Link href={f.href("/sessions", undefined, { keepAd: false })} className="inline-flex h-8 items-center gap-1.5 rounded-lg border bg-card px-2.5 text-sm hover:border-border-strong"><ArrowLeft className="size-3.5" />{UI2.sessions}</Link>}>
      {s.isLoading && <><CardSkeleton className="h-16" /><CardSkeleton className="h-96" /></>}
      {notFound && (s.error as { status?: number })?.status === 404
        ? <EmptyState title={PAGES["/sessions/[id]"].empty.title} body={PAGES["/sessions/[id]"].empty.body} cta={UI.session.back} href={f.href("/sessions", undefined, { keepAd: false })} />
        : notFound && <ErrorState error={s.error} onRetry={() => s.refetch()} />}
      {d && (
        <>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-xl border bg-card px-4 py-3 text-sm">
            <span className="inline-flex items-center gap-1.5"><Megaphone className="size-4 text-muted-foreground" />{[sourceLabel(d.source), d.utm_campaign, d.ad_id].filter(Boolean).join(" · ")}</span>
            <span className="inline-flex items-center gap-1.5"><DeviceIcon device={d.device} className="text-muted-foreground" />{deviceLabel(d.device)} · {browserLabel(d.browser)} / {osLabel(d.os)}</span>
            <span className="inline-flex items-center gap-1.5 tabular-nums"><Clock className="size-4 text-muted-foreground" />{duration(d.duration_s)}</span>
            <span className="inline-flex items-center gap-1.5"><Target className="size-4 text-muted-foreground" />
              {d.goal_reached ? <Pill tone="green">{UI.session.reached}</Pill> : <Pill tone="muted">{UI.session.notReached}</Pill>}</span>
            <SessionBadges rage={d.has_rage_click} error={d.has_error} goal={false} />
            {d.ad_id && <Link href={f.href("/sessions", { ad_id: d.ad_id }, { keepAd: false })} className="ml-auto font-medium text-accent-text hover:underline">{UI.session.adSessions}</Link>}
          </div>

          <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
            <section>
              {rec.isLoading && <CardSkeleton className="h-96" />}
              {rec.data && playable && <RecordingPlayer ref={player} events={rec.data.events} startedAt={startedAt} initialMs={initialMs} onTime={onTime} />}
              {playable && (
                <MomentsStrip moments={moments} durationMs={(d.duration_s ?? 0) * 1000} currentMs={cur}
                  onSeek={(ms) => player.current?.seek(Math.max(0, ms - 1000))} onlyMoments={onlyMoments} onOnlyMoments={setOnlyMoments} />
              )}
              {!rec.isLoading && !playable && (
                d.recording === "expired"
                  ? <EmptyState icon={<VideoOff className="size-5" />} title={T.recordingExpired} body={T.recordingExpiredHint} className="py-20" />
                  : <EmptyState icon={<VideoOff className="size-5" />} title={T.recordingMissing} body={T.recordingBroken} className="py-20" />
              )}
            </section>
            <aside className="space-y-4">
              <SessionSummaryCard id={id} />
              <QualityPanel d={d} />
              <FrustrationPanel d={d} />
              <div className="rounded-xl border bg-card p-3">
              <h2 className="mb-2 px-2 text-sm font-semibold">{UI.session.flow} <span className="font-normal text-muted-foreground">{UI.session.flowHint}</span></h2>
              <Timeline events={d.timeline_events ?? d.events} currentMs={playable ? cur : undefined} onSeek={(ms) => player.current?.seek(ms)} />
              </div>
            </aside>
          </div>
        </>
      )}
    </PageFrame>
  );
}
