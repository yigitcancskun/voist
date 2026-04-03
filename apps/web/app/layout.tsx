import type { Metadata } from "next";
import type { ReactNode } from "react";

import "./globals.css";
import { TooltipProvider } from "@/components/ui/tooltip";

export const metadata: Metadata = {
  title: "voist Dashboard",
  description: "Voice AI quality control and DPO approval surface",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-svh bg-background antialiased">
        <TooltipProvider>{children}</TooltipProvider>
      </body>
    </html>
  );
}
