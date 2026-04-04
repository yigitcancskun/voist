import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  typedRoutes: true,
  experimental: {
    optimizePackageImports: ["@hugeicons/react", "lucide-react", "recharts"],
  },
};

export default nextConfig;
