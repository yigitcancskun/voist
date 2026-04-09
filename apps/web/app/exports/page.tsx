import { ExportsWorkspace } from "@/components/dashboard/exports-workspace";
import { getExportBatches, getReviewCases } from "@/lib/api";

export default async function ExportsPage() {
  const exportBatches = await getExportBatches(24).catch(() => []);
  const reviewCases = await getReviewCases({ limit: 200, approved: "approved" }).catch(() => []);

  return (
    <div className="mx-auto w-full max-w-[1520px] px-7 py-7 sm:px-10 sm:py-8 lg:px-12 lg:py-10">
      <ExportsWorkspace initialBatches={exportBatches} initialCases={reviewCases} />
    </div>
  );
}
