import type { NextConfig } from "next";

const isDevelopment = process.env.NODE_ENV === "development";

const nextConfig: NextConfig = {
  typedRoutes: true,
  distDir: isDevelopment ? ".next-dev" : ".next",
  output: "standalone",
  experimental: {
    optimizePackageImports: ["@hugeicons/react", "lucide-react", "recharts"],
  },
};

export default nextConfig;
