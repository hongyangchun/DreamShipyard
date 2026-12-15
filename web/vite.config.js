import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { Readable } from "node:stream";
import zlib from "node:zlib";
import { defineConfig } from "vite";
import cfConfig from "./cloudflare.config.ts";
import worker from "./worker.js";

const PRECOMPRESS_TARGETS = [
  { urlPath: "/data/ship_bootstrap.json", relPath: "data/ship_bootstrap.json", contentType: "application/json; charset=utf-8" },
  { urlPath: "/data/ship_catalog.json", relPath: "data/ship_catalog.json", contentType: "application/json; charset=utf-8" },
  { urlPath: "/models/obsidian_pearl.glb", relPath: "models/obsidian_pearl.glb", contentType: "model/gltf-binary" },
];

function mimeForExt(filePath) {
  if (filePath.endsWith(".glb")) return "model/gltf-binary";
  if (filePath.endsWith(".json")) return "application/json; charset=utf-8";
  if (filePath.endsWith(".wasm")) return "application/wasm";
  if (filePath.endsWith(".js")) return "text/javascript; charset=utf-8";
  return "application/octet-stream";
}

function collectPrecompressTargets(publicDir) {
  const list = [...PRECOMPRESS_TARGETS];
  const dracoDir = path.join(publicDir, "draco");
  if (fs.existsSync(dracoDir)) {
    for (const name of fs.readdirSync(dracoDir).sort()) {
      if (name.endsWith(".wasm") || name.endsWith(".js")) {
        list.push({
          urlPath: `/draco/${name}`,
          relPath: `draco/${name}`,
          contentType: mimeForExt(name),
        });
      }
    }
  }
  return list;
}

function buildAssetCompressionTable(publicDir, computeCompressed) {
  const entries = {};
  const buffers = new Map();
  for (const item of collectPrecompressTargets(publicDir)) {
    const fullPath = path.join(publicDir, item.relPath);
    if (!fs.existsSync(fullPath)) continue;
    const rawBuf = fs.readFileSync(fullPath);
    const hash = crypto.createHash("sha256").update(rawBuf).digest("hex").slice(0, 8);
    let brBuf = null;
    let gzBuf = null;
    if (computeCompressed) {
      const candidateBr = zlib.brotliCompressSync(rawBuf, {
        params: {
          [zlib.constants.BROTLI_PARAM_QUALITY]: 11,
          [zlib.constants.BROTLI_PARAM_SIZE_HINT]: rawBuf.byteLength,
        },
      });
      if (candidateBr.byteLength < rawBuf.byteLength) brBuf = candidateBr;
      const candidateGz = zlib.gzipSync(rawBuf, { level: 9 });
      if (candidateGz.byteLength < rawBuf.byteLength) gzBuf = candidateGz;
      buffers.set(item.relPath, { brBuf, gzBuf });
    }
    entries[item.urlPath] = {
      contentType: item.contentType,
      hash,
      raw: rawBuf.byteLength,
      br: brBuf ? brBuf.byteLength : null,
      gz: gzBuf ? gzBuf.byteLength : null,
    };
  }
  return { entries, buffers };
}

function formatAssetManifestModule(entries) {
  const keys = Object.keys(entries).sort();
  const body = keys
    .map((k) => {
      const e = entries[k];
      return [
        `  ${JSON.stringify(k)}: Object.freeze({`,
        `    contentType: ${JSON.stringify(e.contentType)},`,
        `    hash: ${JSON.stringify(e.hash)},`,
        `    raw: ${e.raw},`,
        `    br: ${e.br === null ? "null" : e.br},`,
        `    gz: ${e.gz === null ? "null" : e.gz},`,
        "  }),",
      ].join("\n");
    })
    .join("\n");
  return [
    "/**",
    " * Deterministic content hashes & exact raw / Brotli (q11) / Gzip (q9) byte lengths",
    " * for pre-compressed static assets served by `web/worker.js` with `encodeBody: \"manual\"`.",
    " */",
    "export const COMPRESSED_ASSETS = Object.freeze({",
    body,
    "});",
    "",
  ].join("\n");
}

function createWorkerMiddleware(rootDir, assetRootDir, fallbackHtmlPath) {
  const assetsEnv = { ASSETS: createLocalAssetsBinding(rootDir, assetRootDir, fallbackHtmlPath) };
  return async (req, res, next) => {
    const rawUrl = req.url || "/";
    const isWorkerPath =
      rawUrl.startsWith("/media/") ||
      rawUrl.startsWith("/models/") ||
      rawUrl.startsWith("/data/") ||
      rawUrl.startsWith("/draco/");
    if (!isWorkerPath) {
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
  };
}

function createLocalAssetsBinding(rootDir, assetRootDir, fallbackHtmlPath) {
  const indexHtmlPath = fallbackHtmlPath || path.resolve(rootDir, "index.html");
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
      const filePath = path.resolve(assetRootDir, rel);
      // Mirror Cloudflare Workers Static Assets `notFoundHandling: "single-page-application"`
      if (!filePath.startsWith(assetRootDir + path.sep) || !fs.existsSync(filePath)) {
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
  let isBuild = false;
  let isPreview = false;
  let cachedTable = null;

  const getTable = () => {
    if (!cachedTable) {
      const publicDir = path.resolve(rootDir, "public");
      cachedTable = buildAssetCompressionTable(publicDir, isBuild);
    }
    return cachedTable;
  };

  return {
    name: "dreamshipyard-cloudflare-build-output",
    configResolved(config) {
      rootDir = config.root;
      outDir = config.build.outDir || "dist";
      isBuild = config.command === "build";
      isPreview = process.env.CLOUDFLARE_PREVIEW_BUILD === "true";
      cachedTable = null;
    },
    transformIndexHtml(html) {
      const { entries } = getTable();
      const boot = entries["/data/ship_bootstrap.json"];
      const cat = entries["/data/ship_catalog.json"];
      const glb = entries["/models/obsidian_pearl.glb"];

      const bootstrapUrl = boot ? `/data/ship_bootstrap.json?v=${boot.hash}` : "/data/ship_bootstrap.json";
      const catalogUrl = cat ? `/data/ship_catalog.json?v=${cat.hash}` : "/data/ship_catalog.json";
      const glbUrl = glb ? `/models/obsidian_pearl.glb?v=${glb.hash}` : "/models/obsidian_pearl.glb";

      const assetConfig = {
        bootstrap: { url: bootstrapUrl, rawBytes: boot?.raw || 0, wireBytes: boot?.br || boot?.raw || 0 },
        catalog: { url: catalogUrl, rawBytes: cat?.raw || 0, wireBytes: cat?.br || cat?.raw || 0 },
        glb: { url: glbUrl, rawBytes: glb?.raw || 0, wireBytes: glb?.br || glb?.raw || 0 },
      };

      const previewPath = path.resolve(rootDir, "src", "assets", "loading-preview.webp");
      const previewUri = fs.existsSync(previewPath)
        ? `data:image/webp;base64,${fs.readFileSync(previewPath).toString("base64")}`
        : "";
      const outHtml = html.replace("%LOADING_PREVIEW_DATA_URI%", previewUri);

      return {
        html: outHtml,
        tags: [
          {
            tag: "link",
            attrs: { rel: "preload", href: bootstrapUrl, as: "fetch", crossorigin: "anonymous" },
            injectTo: "head",
          },
          {
            tag: "link",
            attrs: { rel: "preload", href: glbUrl, as: "fetch", crossorigin: "anonymous" },
            injectTo: "head",
          },
          {
            tag: "script",
            children: `window.__DREAMSHIPYARD_ASSETS__=${JSON.stringify(assetConfig)};`,
            injectTo: "head",
          },
        ],
      };
    },
    configureServer(server) {
      const publicDir = path.resolve(rootDir, "public");
      server.middlewares.use(createWorkerMiddleware(rootDir, publicDir, path.resolve(rootDir, "index.html")));
    },
    configurePreviewServer(server) {
      const distDir = path.resolve(rootDir, outDir);
      server.middlewares.use(createWorkerMiddleware(rootDir, distDir, path.join(distDir, "index.html")));
    },
    closeBundle() {
      const outputRoot = path.resolve(rootDir, ".cloudflare", "output", "v1");
      const defaultWorkerDir = path.join(outputRoot, "workers", "default");
      const bundleDir = path.join(defaultWorkerDir, "bundle");
      const assetsDir = path.join(defaultWorkerDir, "assets");
      const distDir = path.resolve(rootDir, outDir);

      // 1. Emit pre-compressed Brotli (q11) + Gzip (q9) sibling files into dist/
      const { entries, buffers } = getTable();
      for (const [relPath, { brBuf, gzBuf }] of buffers.entries()) {
        const distTarget = path.join(distDir, relPath);
        if (brBuf) fs.writeFileSync(`${distTarget}.br`, brBuf);
        if (gzBuf) fs.writeFileSync(`${distTarget}.gz`, gzBuf);
      }

      // 2. Sync deterministic assetManifest.js so worker & tests always match exact hashes & sizes
      const manifestSource = formatAssetManifestModule(entries);
      const manifestPath = path.resolve(rootDir, "assetManifest.js");
      const existingManifest = fs.existsSync(manifestPath) ? fs.readFileSync(manifestPath, "utf-8") : "";
      if (existingManifest !== manifestSource) {
        fs.writeFileSync(manifestPath, manifestSource);
      }

      // 3. Emit Cloudflare Workers output v1 directory for `cf build` / `cf dev` / `cf deploy`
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
            "assetManifest.js": { type: "esm" },
          },
        },
      };
      fs.writeFileSync(
        path.join(defaultWorkerDir, "worker.config.json"),
        `${JSON.stringify(workerOutputConfig, null, 2)}\n`
      );

      for (const file of ["worker.js", "mediaManifest.js", "assetManifest.js"]) {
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
