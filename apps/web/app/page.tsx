import { DashboardShell } from "@/components/dashboard-shell";
import { getLiveSessions, getMetrics, getPendingCandidates, getSessionDetail } from "@/lib/api";

export default async function HomePage() {
  const [metrics, sessions, candidates] = await Promise.allSettled([
    getMetrics(),
    getLiveSessions(),
    getPendingCandidates(),
  ]);

  const resolvedMetrics =
    metrics.status === "fulfilled"
      ? metrics.value
      : {
          balanced_accuracy: null,
          average_latency_ms: null,
          handoff_rate: 0,
          judge_score_mean: null,
          active_sessions: 0,
        };

  const resolvedSessions = sessions.status === "fulfilled" ? sessions.value : [];
  const resolvedCandidates = candidates.status === "fulfilled" ? candidates.value : [];
  const initialDetail = resolvedSessions[0]
    ? await getSessionDetail(resolvedSessions[0].id)
    : null;

  return (
    <DashboardShell
      initialMetrics={resolvedMetrics}
      initialSessions={resolvedSessions}
      initialDetail={initialDetail}
      initialCandidates={resolvedCandidates}
    />
  );
}
