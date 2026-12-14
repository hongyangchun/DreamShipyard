/**
 * Exact byte lengths for static `/media/*` assets served by `web/worker.js`
 * (used when Cloudflare Workers `env.ASSETS.fetch()` omits `content-length`).
 */
export const MEDIA_SIZES = Object.freeze({
  "/media/obsidian-pearl-promo-poster.jpg": 97022,
  "/media/obsidian-pearl-promo-v5.mp4": 19998128,
});
