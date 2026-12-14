import fs from "node:fs";
import path from "node:path";
import { Readable } from "node:stream";
import { defineConfig } from "vite";
import cfConfig from "./cloudflare.config.ts";
import worker from "./worker.js";

function createLocalAssetsBinding(rootDir, publicDir) {
  const indexHtmlPath = path.resolve(rootDir, "index.html");
  const spaFallback = (method) => {
    const html = fs.readFileSync(indexHtmlPath);
    const headers = new Headers({
      "content-type": "text/html; charset=utf-8",
      "content-length": String(html.byteLength),
    });
    return new Response(method === "HEAD" ? null : html, { status: 200, headers });
  };

  return {
    async fetch(req) {
      const { pathname } = new URL(req.url);
      const rel = pathname.replace(/^\/+/, "");
      const filePath = path.resolve(publicDir, rel);
      // Mirror Cloudflare Workers Static Assets `notFoundHandling: "single-page-application"`
      if (!filePath.startsWith(publicDir + path.sep) || !fs.existsSync(filePath)) {
        return spaFallback(req.method);
      }
      const stat = fs.statSync(filePath);
      if (!stat.isFile()) return spaFallback(req.method);
      const headers = new Headers({
        "content-length": String(stat.size),
        etag: `"${stat.size}-${Math.trunc(stat.mtimeMs)}"`,
      });
      if (req.method === "HEAD") {
        return new Response(null, { status: 200, headers });
      }
      const nodeStream = fs.createReadStream(filePath);
      return new Response(Readable.toWeb(nodeStream), { status: 200, headers });
    },
  };
}

function dreamshipyardCloudflarePlugin() {
  let rootDir = process.cwd();
  let outDir = "dist";
  let isPreview = false;

  return {
    name: "dreamshipyard-cloudflare-build-output",
    configResolved(config) {
      rootDir = config.root;
      outDir = config.build.outDir || "dist";
      isPreview = process.env.CLOUDFLARE_PREVIEW_BUILD === "true";
    },
    configureServer(server) {
      const publicDir = path.resolve(rootDir, "public");
      const assetsEnv = { ASSETS: createLocalAssetsBinding(rootDir, publicDir) };
      server.middlewares.use(async (req, res, next) => {
        const rawUrl = req.url || "/";
        if (!rawUrl.startsWith("/media/")) {
          res.setHeader("X-Content-Type-Options", "nosniff");
          res.setHeader("Referrer-Policy", "strict-origin-when-cross-origin");
          next();
          return;
        }
        try {
          const origin = `http://${req.headers.host || "127.0.0.1:5173"}`;
          const headers = new Headers();
          for (const [k, v] of Object.entries(req.headers)) {
            if (Array.isArray(v)) headers.set(k, v.join(", "));
            else if (typeof v === "string") headers.set(k, v);
          }
          const workerReq = new Request(`${origin}${rawUrl}`, {
            method: req.method || "GET",
            headers,
          });
          const workerRes = await worker.fetch(workerReq, assetsEnv, { waitUntil() {} });
          res.statusCode = workerRes.status;
          for (const [k, v] of workerRes.headers.entries()) {
            res.setHeader(k, v);
          }
          if (!workerRes.body || req.method === "HEAD") {
            res.end();
            return;
          }
          Readable.fromWeb(workerRes.body).pipe(res);
        } catch (err) {
          next(err);
        }
      });
    },
    closeBundle() {
      const outputRoot = path.resolve(rootDir, ".cloudflare", "output", "v1");
      const defaultWorkerDir = path.join(outputRoot, "workers", "default");
      const bundleDir = path.join(defaultWorkerDir, "bundle");
      const assetsDir = path.join(defaultWorkerDir, "assets");
      const distDir = path.resolve(rootDir, outDir);

      fs.rmSync(path.resolve(rootDir, ".cloudflare", "output"), { recursive: true, force: true });
      fs.mkdirSync(bundleDir, { recursive: true });
      fs.mkdirSync(assetsDir, { recursive: true });

      const rootConfig = {
        producer: { name: "dreamshipyard-vite", version: "1.0.0" },
        buildContext: { isPreview },
      };
      fs.writeFileSync(path.join(outputRoot, "config.json"), `${JSON.stringify(rootConfig, null, 2)}\n`);

      const { entrypoint: _ignoredEntrypoint, ...workerCfg } = cfConfig.worker;
      const workerOutputConfig = {
        ...workerCfg,
        manifest: {
          type: "complete",
          mainModule: "worker.js",
          modules: {
            "worker.js": { type: "esm" },
            "mediaManifest.js": { type: "esm" },
          },
        },
      };
      fs.writeFileSync(
        path.join(defaultWorkerDir, "worker.config.json"),
        `${JSON.stringify(workerOutputConfig, null, 2)}\n`
      );

      for (const file of ["worker.js", "mediaManifest.js"]) {
        fs.copyFileSync(path.resolve(rootDir, file), path.join(bundleDir, file));
      }
      fs.cpSync(distDir, assetsDir, { recursive: true, dereference: true });
    },
  };
}

export default defineConfig({
  base: "./",
  plugins: [dreamshipyardCloudflarePlugin()],
  build: {
    target: "esnext",
    outDir: "dist",
    sourcemap: false,
    chunkSizeWarningLimit: 750,
    rollupOptions: {
      output: {
        manualChunks: {
          three: ["three"],
        },
      },
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
  },
  preview: {
    host: "127.0.0.1",
    port: 4173,
  },
});
