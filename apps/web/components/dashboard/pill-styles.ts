import { cn } from "@/lib/utils";

const dashboardPillBase =
  "h-10 rounded-full px-4 text-base font-semibold";

export function dashboardPillClassName(className?: string) {
  return cn(dashboardPillBase, className);
}

export function dashboardStatusPillClassName(
  state: "LIVE" | "OFFLINE",
  className?: string,
) {
  return cn(
    dashboardPillBase,
    state === "LIVE"
      ? "border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-50"
      : "border-red-200 bg-red-50 text-red-700 hover:bg-red-50",
    className,
  );
}
