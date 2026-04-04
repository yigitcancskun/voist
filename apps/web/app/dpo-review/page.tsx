import { DpoReviewConsole } from "@/components/dashboard/dpo-review-console";
import { getPendingCandidates } from "@/lib/api";

export default async function DpoReviewPage() {
  const candidates = await getPendingCandidates().catch(() => []);

  return <DpoReviewConsole initialCandidates={candidates} />;
}
