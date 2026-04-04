import { SessionIntelligenceConsole } from "@/components/dashboard/session-intelligence-console";
import { getHandoffSettings, getLiveSessions, getMetrics, getSessionDetail } from "@/lib/api";

export default async function SessionIntelligencePage() {
  const [metricsResult, sessionsResult, settingsResult] = await Promise.allSettled([
    getMetrics(),
    getLiveSessions(),
    getHandoffSettings(),
  ]);

  const metrics =
    metricsResult.status === "fulfilled"
      ? metricsResult.value
      : {
          balanced_accuracy: null,
          average_latency_ms: null,
          handoff_rate: 0,
          judge_score_mean: null,
          active_sessions: 0,
        };

  const sessions = sessionsResult.status === "fulfilled" ? sessionsResult.value : [];
  const detail = sessions[0] ? await getSessionDetail(sessions[0].id) : null;
  const settings = settingsResult.status === "fulfilled" ? settingsResult.value : null;

  return <SessionIntelligenceConsole metrics={metrics} detail={detail} settings={settings} />;
}
