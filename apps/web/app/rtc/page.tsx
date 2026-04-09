import { LiveMonitorConsole } from "@/components/dashboard/live-monitor-console";
import { getRecentSessions, getSessionDetail } from "@/lib/api";

export default async function RTCPage() {
  const sessions = await getRecentSessions().catch(() => []);
  const detail = sessions[0] ? await getSessionDetail(sessions[0].id) : null;

  return (
    <div className="w-full px-7 py-7 sm:px-10 sm:py-8 lg:px-12 lg:py-10">
      <LiveMonitorConsole initialDetail={detail} initialSessions={sessions} />
    </div>
  );
}
