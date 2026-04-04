import { LiveOpsConsole } from "@/components/dashboard/live-ops-console";
import { getLiveSessions, getPendingCandidates, getSessionDetail } from "@/lib/api";

export default async function LiveOpsPage() {
  const [sessionsResult, candidatesResult] = await Promise.allSettled([
    getLiveSessions(),
    getPendingCandidates(),
  ]);

  const sessions = sessionsResult.status === "fulfilled" ? sessionsResult.value : [];
  const candidates = candidatesResult.status === "fulfilled" ? candidatesResult.value : [];
  const detail = sessions[0] ? await getSessionDetail(sessions[0].id) : null;

  return (
    <LiveOpsConsole
      initialSessions={sessions}
      initialDetail={detail}
      initialQueueCount={candidates.length}
    />
  );
}
