import type { Metadata } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import type { ReactNode } from "react";

import "./globals.css";
import { TopNavigation } from "@/components/dashboard/top-navigation";
import { TooltipProvider } from "@/components/ui/tooltip";

const plusJakartaSans = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

export const metadata: Metadata = {
  title: "voist",
  description: "voist operator workspace",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: ReactNode;
}>) {
  return (
    <html lang="en">
      <body className={`${plusJakartaSans.variable} min-h-svh bg-background font-normal antialiased`}>
        <TooltipProvider>
          <TopNavigation />
          <main className="mx-auto w-full max-w-[1600px] px-4 py-4 md:px-6">{children}</main>
        </TooltipProvider>
      </body>
    </html>
  );
}
