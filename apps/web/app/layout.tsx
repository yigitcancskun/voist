import type { Metadata } from "next";
import type { ReactNode } from "react";

import "./globals.css";
import { TopNavigation } from "@/components/dashboard/top-navigation";
import { TooltipProvider } from "@/components/ui/tooltip";

export const metadata: Metadata = {
  title: "voist RTC",
  description: "Real-time voice conversation workspace",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-svh bg-background antialiased">
        <TooltipProvider>
          <TopNavigation />
          <main className="mx-auto w-full max-w-[1600px] px-4 py-4 md:px-6">{children}</main>
        </TooltipProvider>
      </body>
    </html>
  );
}
