import type { NextConfig } from "next";
const nextConfig: NextConfig = {
  ...(process.env.TIDE_STANDALONE_BUILD === "true" && { output: "standalone" as const }),
  // The browser harness checks every request. Use a single effect lifecycle
  // in its dev server, without production's speculative route prefetches.
  ...(process.env.TIDE_E2E_MODE && { reactStrictMode: false, agentRules: false }),
  poweredByHeader: false,
  images: { qualities: [75, 90] },
};
export default nextConfig;
