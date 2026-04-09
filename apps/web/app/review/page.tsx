import { ReviewWorkspace } from "@/components/dashboard/review-workspace";
import { getReviewCases } from "@/lib/api";

export default async function ReviewPage() {
  const reviewCases = await getReviewCases({ limit: 80 }).catch(() => []);

  return (
    <div className="mx-auto w-full max-w-[1520px] px-7 py-7 sm:px-10 sm:py-8 lg:px-12 lg:py-10">
      <ReviewWorkspace initialCases={reviewCases} />
    </div>
  );
}
