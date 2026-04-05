import { LiveMonitorConsole } from "@/components/dashboard/live-monitor-console";
import { getRecentSessions, getSessionDetail } from "@/lib/api";

export default async function RTCPage() {
  const sessions = await getRecentSessions().catch(() => []);
  const detail = sessions[0] ? await getSessionDetail(sessions[0].id) : null;

  return <LiveMonitorConsole initialDetail={detail} initialSessions={sessions} mode="rtc" />;
}
