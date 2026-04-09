import { EvaluationWorkspace } from "@/components/dashboard/evaluation-workspace";
import { getEvaluationRuns, getReviewCases } from "@/lib/api";

export default async function EvaluationPage() {
  const evaluationRuns = await getEvaluationRuns(24).catch(() => []);
  const reviewCases = await getReviewCases({ limit: 120 }).catch(() => []);

  return (
    <div className="mx-auto w-full max-w-[1520px] px-7 py-7 sm:px-10 sm:py-8 lg:px-12 lg:py-10">
      <EvaluationWorkspace initialRuns={evaluationRuns} initialCases={reviewCases} />
    </div>
  );
}
