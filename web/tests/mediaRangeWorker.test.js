import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import worker, { parseByteRange } from "../worker.js";
import { MEDIA_SIZES } from "../mediaManifest.js";

const CF_ASSET_HARD_CAP_BYTES = 25 * 1024 * 1024;
const PROMO_MP4_CAP_BYTES = 22 * 1024 * 1024;

function makeStream(chunks) {
  let index = 0;
  let cancelled = false;
  const stream = new ReadableStream(
    {
      pull(controller) {
        if (index < chunks.length) {
          controller.enqueue(chunks[index++]);
        } else {
          controller.close();
        }
      },
      cancel() {
        cancelled = true;
      },
    },
    { highWaterMark: 0 }
  );
  return {
    stream,
    wasCancelled: () => cancelled,
    readsCount: () => index,
  };
}

function makeEnv(bytes, { status = 200, contentType = "video/mp4", chunks = null, omitContentLength = false } = {}) {
  const data = bytes instanceof Uint8Array ? bytes : new TextEncoder().encode(bytes);
  let lastTracker = null;
  let lastRequestUrl = null;
  return {
    getLastTracker: () => lastTracker,
    getLastRequestUrl: () => lastRequestUrl,
    ASSETS: {
      async fetch(req) {
        lastRequestUrl = req.url;
        if (status !== 200) {
          return new Response("Not Found", { status });
        }
        const headers = new Headers({ etag: '"dreamshipyard-v5"' });
        if (!omitContentLength) headers.set("content-length", String(data.byteLength));
        if (contentType) headers.set("content-type", contentType);
        if (req.method === "HEAD") {
          return new Response(null, { status: 200, headers });
        }
        const parts = chunks || [data];
        lastTracker = makeStream(parts);
        return new Response(lastTracker.stream, { status: 200, headers });
      },
    },
  };
}

test("MEDIA_SIZES matches exact on-disk byte lengths and respects Cloudflare 25 MiB asset cap", () => {
  const mediaDir = path.resolve(import.meta.dirname, "..", "public", "media");
  const entries = fs.readdirSync(mediaDir).sort();
  const actualSizes = {};
  for (const name of entries) {
    const size = fs.statSync(path.join(mediaDir, name)).size;
    actualSizes[`/media/${name}`] = size;
    assert.ok(size > 0, `Empty media file: ${name}`);
    assert.ok(size < CF_ASSET_HARD_CAP_BYTES, `Asset ${name} (${size} B) exceeds 25 MiB Workers limit`);
    if (name.endsWith(".mp4")) {
      assert.ok(size <= PROMO_MP4_CAP_BYTES, `Promo MP4 ${name} (${size} B) exceeds 22 MiB cap`);
    }
  }
  assert.deepEqual(MEDIA_SIZES, actualSizes);

  const glbPath = path.resolve(import.meta.dirname, "..", "public", "models", "obsidian_pearl.glb");
  const glbSize = fs.statSync(glbPath).size;
  assert.ok(glbSize > 0 && glbSize < CF_ASSET_HARD_CAP_BYTES, `GLB (${glbSize} B) exceeds 25 MiB Workers limit`);
});

test("parseByteRange handles explicit, open-ended, suffix, clamped, and 416 invalid ranges", () => {
  assert.equal(parseByteRange(null, 4096), null);
  assert.equal(parseByteRange("   ", 4096), null);

  assert.deepEqual(parseByteRange("bytes=0-1023", 4096), { start: 0, end: 1023 });
  assert.deepEqual(parseByteRange("bytes=1024-", 4096), { start: 1024, end: 4095 });
  assert.deepEqual(parseByteRange("bytes=-512", 4096), { start: 3584, end: 4095 });
  assert.deepEqual(parseByteRange("bytes=3900-9999", 4096), { start: 3900, end: 4095 });
  assert.deepEqual(parseByteRange("bytes=-9999", 4096), { start: 0, end: 4095 });

  assert.deepEqual(parseByteRange("bytes=4096-4100", 4096), { error: 416 });
  assert.deepEqual(parseByteRange("bytes=2000-1000", 4096), { error: 416 });
  assert.deepEqual(parseByteRange("bytes=-0", 4096), { error: 416 });
  assert.deepEqual(parseByteRange("bytes=0-1, 4-5", 4096), { error: 416 });
  assert.deepEqual(parseByteRange("items=0-5", 4096), { error: 416 });
  assert.deepEqual(parseByteRange("bytes=0-1", 0), { error: 416 });
});

test("worker handles full GET 200 and HEAD 200 with immutable cache & security headers", async () => {
  const payload = new Uint8Array(2048);
  for (let i = 0; i < payload.length; i += 1) payload[i] = i & 0xff;
  const env = makeEnv(payload);

  const headRes = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4", { method: "HEAD" }),
    env
  );
  assert.equal(headRes.status, 200);
  assert.equal(headRes.headers.get("accept-ranges"), "bytes");
  assert.equal(headRes.headers.get("content-length"), "2048");
  assert.equal(headRes.headers.get("content-type"), "video/mp4");
  assert.equal(headRes.headers.get("cache-control"), "public, max-age=31536000, immutable");
  assert.equal(headRes.headers.get("x-content-type-options"), "nosniff");
  assert.equal(headRes.headers.get("referrer-policy"), "strict-origin-when-cross-origin");
  assert.equal((await headRes.arrayBuffer()).byteLength, 0);

  const getRes = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4", { method: "GET" }),
    env
  );
  assert.equal(getRes.status, 200);
  assert.equal(getRes.headers.get("accept-ranges"), "bytes");
  assert.equal(getRes.headers.get("content-length"), "2048");
  assert.equal(getRes.headers.get("x-content-type-options"), "nosniff");
  const body = new Uint8Array(await getRes.arrayBuffer());
  assert.deepEqual(body, payload);
});

test("worker streams 206 Partial Content for explicit, open-ended, and suffix byte ranges", async () => {
  const payload = new Uint8Array(4096);
  for (let i = 0; i < payload.length; i += 1) payload[i] = (i * 7) & 0xff;
  const chunks = [
    payload.subarray(0, 1024),
    payload.subarray(1024, 2048),
    payload.subarray(2048, 3072),
    payload.subarray(3072, 4096),
  ];

  // 1) Explicit Range: bytes=0-1023 with early upstream cancel after chunk 1
  const env1 = makeEnv(payload, { chunks });
  const r1 = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4", {
      headers: { Range: "bytes=0-1023" },
    }),
    env1
  );
  assert.equal(r1.status, 206);
  assert.equal(r1.headers.get("content-range"), "bytes 0-1023/4096");
  assert.equal(r1.headers.get("content-length"), "1024");
  assert.equal(r1.headers.get("accept-ranges"), "bytes");
  assert.deepEqual(new Uint8Array(await r1.arrayBuffer()), payload.subarray(0, 1024));
  assert.equal(env1.getLastTracker().wasCancelled(), true);
  assert.equal(env1.getLastTracker().readsCount(), 1);

  // 2) Open-ended Range: bytes=1024-
  const env2 = makeEnv(payload, { chunks });
  const r2 = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4", {
      headers: { Range: "bytes=1024-" },
    }),
    env2
  );
  assert.equal(r2.status, 206);
  assert.equal(r2.headers.get("content-range"), "bytes 1024-4095/4096");
  assert.equal(r2.headers.get("content-length"), "3072");
  assert.deepEqual(new Uint8Array(await r2.arrayBuffer()), payload.subarray(1024, 4096));

  // 3) Suffix Range: bytes=-512
  const env3 = makeEnv(payload, { chunks });
  const r3 = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4", {
      headers: { Range: "bytes=-512" },
    }),
    env3
  );
  assert.equal(r3.status, 206);
  assert.equal(r3.headers.get("content-range"), "bytes 3584-4095/4096");
  assert.equal(r3.headers.get("content-length"), "512");
  assert.deepEqual(new Uint8Array(await r3.arrayBuffer()), payload.subarray(3584, 4096));
});

test("worker returns 416 on out-of-bounds range, 405 on POST, and falls back to MEDIA_SIZES", async () => {
  const env = makeEnv("0123456789");
  const r416 = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4", {
      headers: { Range: "bytes=999-1200" },
    }),
    env
  );
  assert.equal(r416.status, 416);
  assert.equal(r416.headers.get("content-range"), "bytes */10");
  assert.equal(r416.headers.get("accept-ranges"), "bytes");
  assert.equal(env.getLastTracker().wasCancelled(), true);

  const r405 = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4", { method: "POST" }),
    env
  );
  assert.equal(r405.status, 405);
  assert.equal(r405.headers.get("allow"), "GET, HEAD");
  assert.equal(r405.headers.get("x-content-type-options"), "nosniff");

  // Fallback to MEDIA_SIZES when ASSETS omits content-length
  const noLenEnv = makeEnv("FTYP_MOOV_BYTES", { omitContentLength: true });
  const expectedSize = String(MEDIA_SIZES["/media/obsidian-pearl-promo-v5.mp4"]);
  const headRes = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4", { method: "HEAD" }),
    noLenEnv
  );
  assert.equal(headRes.status, 200);
  assert.equal(headRes.headers.get("content-length"), expectedSize);

  const probeRes = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4", {
      headers: { Range: "bytes=0-1" },
    }),
    noLenEnv
  );
  assert.equal(probeRes.status, 206);
  assert.equal(probeRes.headers.get("content-range"), `bytes 0-1/${expectedSize}`);
  assert.equal(await probeRes.text(), "FT");
  assert.equal(noLenEnv.getLastTracker().wasCancelled(), true);
});

test("worker passes through non-media SPA routes to ASSETS with security headers", async () => {
  const htmlEnv = makeEnv("<!doctype html><html><body>Obsidian Pearl</body></html>", {
    contentType: "text/html; charset=utf-8",
  });
  const res = await worker.fetch(new Request("https://ship.qiaclass.com/?watch=promo"), htmlEnv);
  assert.equal(res.status, 200);
  assert.equal(res.headers.get("content-type"), "text/html; charset=utf-8");
  assert.equal(res.headers.get("x-content-type-options"), "nosniff");
  assert.equal(res.headers.get("referrer-policy"), "strict-origin-when-cross-origin");
  assert.ok((await res.text()).includes("Obsidian Pearl"));
  assert.equal(htmlEnv.getLastRequestUrl(), "https://ship.qiaclass.com/?watch=promo");
});

test("worker returns 404 no-store for unknown /media/* paths even when SPA ASSETS returns 200 text/html", async () => {
  let assetsCalls = 0;
  const spaHtml = "<!doctype html><html><body>SPA Index Fallback</body></html>";
  const spaEnv = {
    ASSETS: {
      async fetch() {
        assetsCalls += 1;
        return new Response(spaHtml, {
          status: 200,
          headers: {
            "content-type": "text/html; charset=utf-8",
            "content-length": String(spaHtml.length),
          },
        });
      },
    },
  };

  const getMissing = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/missing.mp4", { method: "GET" }),
    spaEnv
  );
  assert.equal(getMissing.status, 404);
  assert.equal(getMissing.headers.get("cache-control"), "no-store");
  assert.equal(getMissing.headers.get("x-content-type-options"), "nosniff");
  assert.equal(getMissing.headers.get("referrer-policy"), "strict-origin-when-cross-origin");

  const rangeMissing = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/missing.mp4", {
      method: "GET",
      headers: { Range: "bytes=0-100" },
    }),
    spaEnv
  );
  assert.equal(rangeMissing.status, 404);
  assert.equal(rangeMissing.headers.get("cache-control"), "no-store");

  const headMissing = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/missing.mp4", { method: "HEAD" }),
    spaEnv
  );
  assert.equal(headMissing.status, 404);
  assert.equal(headMissing.headers.get("cache-control"), "no-store");
  assert.equal(assetsCalls, 0);

  // Defense-in-depth: even for a manifest-listed path, block unexpected text/html SPA fallback
  const htmlFallbackEnv = makeEnv(spaHtml, { contentType: "text/html; charset=utf-8" });
  const blocked = await worker.fetch(
    new Request("https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4", {
      headers: { Range: "bytes=0-10" },
    }),
    htmlFallbackEnv
  );
  assert.equal(blocked.status, 404);
  assert.equal(blocked.headers.get("cache-control"), "no-store");
  assert.equal(htmlFallbackEnv.getLastTracker().wasCancelled(), true);
});
