import type { NextConfig } from "next";

// Telemetry cannot be switched off from next.config; set NEXT_TELEMETRY_DISABLED=1
// in the environment (see .env.example and the Docker image) for build/start.

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
};

export default nextConfig;
