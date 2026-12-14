/**
 * Cloudflare Worker for DreamShipyard (`https://ship.qiaclass.com`).
 * Handles RFC 9110 HTTP 206 Partial Content byte-range streaming for `/media/*`
 * assets (Safari `Range: bytes=0-1` probes, seeking/scrubbing, immutable caching)
 * and delegates all other routes to static `env.ASSETS` with clean security headers.
 */
import { MEDIA_SIZES } from "./mediaManifest.js";

const ERR_416 = { error: 416 };
const SECURITY_HEADERS = Object.freeze({
  "x-content-type-options": "nosniff",
  "referrer-policy": "strict-origin-when-cross-origin",
});

const isPosInt = (n) => Number.isSafeInteger(n) && n > 0;

function applySecurityHeaders(headers) {
  for (const [k, v] of Object.entries(SECURITY_HEADERS)) {
    if (!headers.has(k)) headers.set(k, v);
  }
  return headers;
}

function logEvent(level, event, detail = {}) {
  const line = JSON.stringify({
    ts: new Date().toISOString(),
    service: "dreamshipyard-worker",
    level,
    event,
    ...detail,
  });
  if (level === "error") console.error(line);
  else console.warn(line);
}

export function parseByteRange(rangeHeader, totalSize) {
  if (!rangeHeader || typeof rangeHeader !== "string") return null;
  const trimmed = rangeHeader.trim();
  if (!trimmed) return null;
  if (!isPosInt(totalSize)) return ERR_416;

  const unitMatch = /^bytes=(.+)$/i.exec(trimmed);
  if (!unitMatch || unitMatch[1].includes(",")) return ERR_416;

  const specMatch = /^(\d*)-(\d*)$/.exec(unitMatch[1].trim());
  if (!specMatch) return ERR_416;

  const [, startStr, endStr] = specMatch;
  if (!startStr && !endStr) return ERR_416;

  if (!startStr) {
    const suffix = Number(endStr);
    if (!isPosInt(suffix)) return ERR_416;
    return { start: Math.max(0, totalSize - suffix), end: totalSize - 1 };
  }

  const start = Number(startStr);
  const end = endStr ? Math.min(Number(endStr), totalSize - 1) : totalSize - 1;
  if (!Number.isSafeInteger(start) || start < 0 || start >= totalSize || Number.isNaN(end) || start > end) {
    return ERR_416;
  }
  return { start, end };
}

export function createSliceStream(sourceStream, start, end) {
  const reader = sourceStream.getReader();
  let offset = 0;

  return new ReadableStream({
    async pull(controller) {
      try {
        while (true) {
          const { done, value } = await reader.read();
          if (done) {
            controller.close();
            return;
          }
          const chunk = value instanceof Uint8Array ? value : new Uint8Array(value);
          if (chunk.byteLength === 0) continue;

          const chunkStart = offset;
          const chunkEnd = offset + chunk.byteLength;
          offset = chunkEnd;
          if (chunkEnd <= start) continue;

          if (chunkStart > end) {
            await reader.cancel();
            controller.close();
            return;
          }
          controller.enqueue(
            chunk.subarray(Math.max(0, start - chunkStart), Math.min(chunk.byteLength, end - chunkStart + 1))
          );
          if (chunkEnd - 1 >= end) {
            await reader.cancel();
            controller.close();
          }
          return;
        }
      } catch (err) {
        await reader.cancel(err).catch(() => {});
        controller.error(err);
      }
    },
    cancel: (reason) => reader.cancel(reason),
  });
}

export function resolveTotalSize(pathname, upstream, mediaSizes = MEDIA_SIZES) {
  const rawLen = upstream.headers.get("content-length")?.trim();
  if (rawLen && /^\d+$/.test(rawLen)) {
    const parsedLen = Number(rawLen);
    if (isPosInt(parsedLen)) return parsedLen;
  }
  const manifestLen = mediaSizes[pathname];
  return isPosInt(manifestLen) ? manifestLen : NaN;
}

function resolveContentType(pathname, upstream) {
  const existing = upstream.headers.get("content-type");
  if (existing) return existing;
  if (pathname.endsWith(".mp4")) return "video/mp4";
  if (pathname.endsWith(".jpg") || pathname.endsWith(".jpeg")) return "image/jpeg";
  if (pathname.endsWith(".png")) return "image/png";
  if (pathname.endsWith(".webp")) return "image/webp";
  return "application/octet-stream";
}

function withSecurityHeaders(response) {
  const headers = applySecurityHeaders(new Headers(response.headers));
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

function notFoundMediaResponse() {
  return new Response("Not Found", {
    status: 404,
    headers: applySecurityHeaders(
      new Headers({
        "content-type": "text/plain; charset=utf-8",
        "cache-control": "no-store",
      })
    ),
  });
}

async function handleMediaRequest(request, env, ctx, pathname) {
  if (request.method !== "GET" && request.method !== "HEAD") {
    logEvent("warn", "media_method_not_allowed", { method: request.method, pathname });
    return new Response("Method Not Allowed", {
      status: 405,
      headers: applySecurityHeaders(new Headers({ allow: "GET, HEAD" })),
    });
  }

  if (!Object.hasOwn(MEDIA_SIZES, pathname)) {
    logEvent("warn", "media_asset_not_in_manifest", { pathname });
    return notFoundMediaResponse();
  }

  const upstream = await env.ASSETS.fetch(
    new Request(request.url, { method: request.method === "HEAD" ? "HEAD" : "GET" })
  );
  if (upstream.status !== 200) {
    if (upstream.status >= 400) {
      logEvent("warn", "media_asset_not_ok", { pathname, status: upstream.status });
    }
    return withSecurityHeaders(upstream);
  }

  const upstreamContentType = (upstream.headers.get("content-type") || "").toLowerCase();
  if (upstreamContentType.startsWith("text/html")) {
    await upstream.body?.cancel().catch(() => {});
    logEvent("warn", "media_spa_fallback_blocked", { pathname, upstreamContentType });
    return notFoundMediaResponse();
  }

  const headers = applySecurityHeaders(
    new Headers({
      "content-type": resolveContentType(pathname, upstream),
      "accept-ranges": "bytes",
      "cache-control": "public, max-age=31536000, immutable",
    })
  );
  const etag = upstream.headers.get("etag");
  if (etag) headers.set("etag", etag);

  const totalSize = resolveTotalSize(pathname, upstream);
  const knownSize = Number.isSafeInteger(totalSize);

  if (request.method === "HEAD") {
    if (knownSize) headers.set("content-length", String(totalSize));
    return new Response(null, { status: 200, headers });
  }

  const rangeHeader = request.headers.get("range");
  const parsed = rangeHeader && knownSize ? parseByteRange(rangeHeader, totalSize) : null;
  if (!parsed) {
    if (knownSize) headers.set("content-length", String(totalSize));
    return new Response(upstream.body, { status: 200, headers });
  }

  if (parsed.error === 416) {
    await upstream.body?.cancel().catch(() => {});
    logEvent("warn", "media_range_not_satisfiable", { pathname, range: rangeHeader, totalSize });
    headers.set("content-range", `bytes */${totalSize}`);
    headers.set("content-length", "0");
    return new Response(null, { status: 416, headers });
  }

  const { start, end } = parsed;
  const sliceLen = end - start + 1;
  headers.set("content-range", `bytes ${start}-${end}/${totalSize}`);
  headers.set("content-length", String(sliceLen));

  let body = upstream.body ? createSliceStream(upstream.body, start, end) : null;
  if (body && typeof FixedLengthStream === "function") {
    const fixed = new FixedLengthStream(sliceLen);
    ctx?.waitUntil?.(body.pipeTo(fixed.writable).catch(() => {}));
    body = fixed.readable;
  }
  return new Response(body, { status: 206, headers });
}

export default {
  async fetch(request, env, ctx) {
    try {
      const { pathname } = new URL(request.url);
      if (pathname.startsWith("/media/")) {
        return await handleMediaRequest(request, env, ctx, pathname);
      }
      const response = await env.ASSETS.fetch(request);
      return withSecurityHeaders(response);
    } catch (err) {
      logEvent("error", "worker_fetch_exception", {
        url: request.url,
        method: request.method,
        message: err instanceof Error ? err.message : String(err),
      });
      return new Response("Internal Server Error", {
        status: 500,
        headers: applySecurityHeaders(new Headers({ "content-type": "text/plain; charset=utf-8" })),
      });
    }
  },
};
