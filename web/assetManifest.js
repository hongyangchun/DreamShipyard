/**
 * Deterministic content hashes & exact raw / Brotli (q11) / Gzip (q9) byte lengths
 * for pre-compressed static assets served by `web/worker.js` with `encodeBody: "manual"`.
 */
export const COMPRESSED_ASSETS = Object.freeze({
  "/data/ship_bootstrap.json": Object.freeze({
    contentType: "application/json; charset=utf-8",
    hash: "2681828c",
    raw: 16546,
    br: 5029,
    gz: 6163,
  }),
  "/data/ship_catalog.json": Object.freeze({
    contentType: "application/json; charset=utf-8",
    hash: "260fdd7b",
    raw: 1139043,
    br: 33669,
    gz: 55362,
  }),
  "/models/obsidian_pearl.glb": Object.freeze({
    contentType: "model/gltf-binary",
    hash: "34d96cb7",
    raw: 2665560,
    br: 670733,
    gz: 807692,
  }),
});
