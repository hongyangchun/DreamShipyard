/**
 * Zero-dependency Cloudflare Workers configuration for DreamShipyard (`cf` CLI).
 * Keep `web/package.json` minimal (Vite 6 + Three.js); deploy via global `cf` CLI.
 */
export default {
  worker: {
    name: "dreamshipyard",
    entrypoint: "./worker.js",
    compatibilityDate: "2026-12-14",
    workersDev: true,
    domains: ["ship.qiaclass.com"],
    assets: {
      notFoundHandling: "single-page-application",
      runWorkerFirst: ["/media/*", "/models/*", "/data/*", "/draco/*"],
    },
    env: {
      ASSETS: { type: "assets" },
    },
    observability: {
      enabled: true,
      logs: {
        enabled: true,
        headSamplingRate: 1,
        invocationLogs: true,
      },
      traces: {
        enabled: true,
        headSamplingRate: 1,
      },
    },
  },
};
