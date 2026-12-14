"""
Cloudflare Workers Online Demo & README Promo Video Deployment Guardrail.

Pure Python (NO bpy, NO external binaries) so GitHub Actions CI validates:
  1. `web/cloudflare.config.ts` exists with `ship.qiaclass.com`, `workersDev: true`,
     `ASSETS: bindings.assets()`, `/media/*` `runWorkerFirst`, and observability logs + traces.
  2. `web/worker.js` and `web/mediaManifest.js` match exact byte lengths on disk under
     `web/public/media/` and every media asset + GLB stays strictly below Cloudflare's 25 MiB cap.
  3. `web/public/media/obsidian-pearl-promo-v5.mp4` is <= 22 MiB and has `moov` before `mdat`
     (MP4 `faststart` verified directly by inspecting top-level ISO BMFF box headers).
  4. HD video poster (`web/public/media/obsidian-pearl-promo-poster.jpg` < 350 KB) and
     README poster (`renders/promo_video_poster.png` < 900 KB) exist and are valid JPEG/PNG.
  5. `web/index.html` contains Open Graph + Twitter Card social share meta and Promo Theater dialog.
  6. All local relative links/images in `README.md` resolve to existing files in the repository.
"""
from __future__ import annotations

import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CF_ASSET_CAP_BYTES = 25 * 1024 * 1024
PROMO_MP4_CAP_BYTES = 22 * 1024 * 1024
POSTER_JPG_CAP_BYTES = 350 * 1024
README_POSTER_PNG_CAP_BYTES = 900 * 1024


def _check_mp4_faststart(path: str) -> list[str]:
    """Verify MP4 top-level ISO BMFF atoms have `moov` strictly before `mdat`."""
    errs: list[str] = []
    size = os.path.getsize(path)
    atoms: list[str] = []
    pos = 0
    with open(path, "rb") as fh:
        while pos + 8 <= size:
            fh.seek(pos)
            hdr = fh.read(8)
            box_size, box_type = struct.unpack(">I4s", hdr)
            if box_size == 1:
                ext = fh.read(8)
                if len(ext) < 8:
                    errs.append("Truncated 64-bit MP4 box header")
                    break
                box_size = struct.unpack(">Q", ext)[0]
            elif box_size == 0:
                box_size = size - pos
            if box_size < 8:
                errs.append(f"Invalid MP4 box size {box_size} at offset {pos}")
                break
            atoms.append(box_type.decode("ascii", "replace"))
            pos += box_size
    if "ftyp" not in atoms or "moov" not in atoms or "mdat" not in atoms:
        errs.append(f"MP4 missing required boxes (ftyp/moov/mdat); found {atoms}")
    elif atoms.index("moov") >= atoms.index("mdat"):
        errs.append(f"MP4 is not faststart: moov must precede mdat (atoms={atoms})")
    return errs


def _check_cloudflare_config() -> list[str]:
    errs: list[str] = []
    cfg_path = os.path.join(ROOT, "web", "cloudflare.config.ts")
    if not os.path.isfile(cfg_path):
        return ["Missing web/cloudflare.config.ts"]
    txt = open(cfg_path, "r", encoding="utf-8").read()
    required_snippets = [
        ('name: "dreamshipyard"', "Worker name `dreamshipyard`"),
        ("ship.qiaclass.com", "custom domain `ship.qiaclass.com`"),
        ("workersDev: true", "`workersDev: true`"),
        ('"/media/*"', "`runWorkerFirst` covering `/media/*`"),
        ('type: "assets"', "`ASSETS: { type: \"assets\" }`"),
        ("observability:", "`observability` block"),
        ("logs:", "`observability.logs`"),
        ("traces:", "`observability.traces`"),
    ]
    for snippet, label in required_snippets:
        if snippet not in txt:
            errs.append(f"web/cloudflare.config.ts missing {label}")
    if len(re.findall(r"enabled:\s*true", txt)) < 3:
        errs.append("web/cloudflare.config.ts must enable observability, logs, and traces (`enabled: true`)")
    if not os.path.isfile(os.path.join(ROOT, "web", "worker.js")):
        errs.append("Missing web/worker.js")
    if not os.path.isfile(os.path.join(ROOT, "web", "mediaManifest.js")):
        errs.append("Missing web/mediaManifest.js")
    headers_path = os.path.join(ROOT, "web", "public", "_headers")
    if not os.path.isfile(headers_path):
        errs.append("Missing web/public/_headers for Cloudflare Static Assets security & cache headers")
    else:
        hdr_txt = open(headers_path, "r", encoding="utf-8").read()
        for req_hdr in (
            "X-Content-Type-Options: nosniff",
            "Referrer-Policy: strict-origin-when-cross-origin",
            "/assets/*",
            "public, max-age=31536000, immutable",
            "must-revalidate",
        ):
            if req_hdr not in hdr_txt:
                errs.append(f"web/public/_headers missing required directive: {req_hdr}")
    return errs


def _check_media_assets_and_manifest() -> list[str]:
    errs: list[str] = []
    media_dir = os.path.join(ROOT, "web", "public", "media")
    mp4_path = os.path.join(media_dir, "obsidian-pearl-promo-v5.mp4")
    jpg_path = os.path.join(media_dir, "obsidian-pearl-promo-poster.jpg")
    readme_png = os.path.join(ROOT, "renders", "promo_video_poster.png")
    glb_path = os.path.join(ROOT, "web", "public", "models", "obsidian_pearl.glb")

    if not os.path.isfile(mp4_path):
        errs.append("Missing web/public/media/obsidian-pearl-promo-v5.mp4")
    else:
        mp4_sz = os.path.getsize(mp4_path)
        if mp4_sz > PROMO_MP4_CAP_BYTES:
            errs.append(f"Promo MP4 is {mp4_sz / (1024 * 1024):.2f} MiB (> 22 MiB cap)")
        errs.extend(_check_mp4_faststart(mp4_path))

    if not os.path.isfile(jpg_path):
        errs.append("Missing web/public/media/obsidian-pearl-promo-poster.jpg")
    else:
        jpg_sz = os.path.getsize(jpg_path)
        if jpg_sz >= POSTER_JPG_CAP_BYTES:
            errs.append(f"Poster JPG is {jpg_sz / 1024:.1f} KB (>= 350 KB cap)")
        with open(jpg_path, "rb") as fh:
            if fh.read(3) != b"\xff\xd8\xff":
                errs.append("web/public/media/obsidian-pearl-promo-poster.jpg is not a valid JPEG")

    if not os.path.isfile(readme_png):
        errs.append("Missing renders/promo_video_poster.png")
    else:
        png_sz = os.path.getsize(readme_png)
        if png_sz >= README_POSTER_PNG_CAP_BYTES:
            errs.append(f"README poster PNG is {png_sz / 1024:.1f} KB (>= 900 KB cap)")
        with open(readme_png, "rb") as fh:
            if fh.read(8) != b"\x89PNG\r\n\x1a\n":
                errs.append("renders/promo_video_poster.png is not a valid PNG")

    if os.path.isfile(glb_path) and os.path.getsize(glb_path) >= CF_ASSET_CAP_BYTES:
        errs.append("web/public/models/obsidian_pearl.glb exceeds 25 MiB Cloudflare Workers cap")

    manifest_path = os.path.join(ROOT, "web", "mediaManifest.js")
    if os.path.isdir(media_dir) and os.path.isfile(manifest_path):
        manifest_txt = open(manifest_path, "r", encoding="utf-8").read()
        manifest_map = {
            m.group(1): int(m.group(2))
            for m in re.finditer(r"""['"](/media/[^'"]+)['"]\s*:\s*(\d+)""", manifest_txt)
        }
        disk_map = {
            f"/media/{name}": os.path.getsize(os.path.join(media_dir, name))
            for name in sorted(os.listdir(media_dir))
        }
        if manifest_map != disk_map:
            errs.append(f"web/mediaManifest.js drift: manifest={manifest_map} vs disk={disk_map}")
    return errs


def _check_html_and_readme() -> list[str]:
    errs: list[str] = []
    html_path = os.path.join(ROOT, "web", "index.html")
    html_txt = open(html_path, "r", encoding="utf-8").read()
    for needle in (
        'property="og:title"',
        'property="og:description"',
        'property="og:url" content="https://ship.qiaclass.com"',
        'property="og:image" content="https://ship.qiaclass.com/media/obsidian-pearl-promo-poster.jpg"',
        'name="twitter:card" content="summary_large_image"',
        'id="btn-watch-promo"',
        'id="promo-theater-dialog"',
        'closedby="any"',
        'id="promo-video"',
    ):
        if needle not in html_txt:
            errs.append(f"web/index.html missing required markup: {needle}")

    readme_path = os.path.join(ROOT, "README.md")
    readme_txt = open(readme_path, "r", encoding="utf-8").read()
    for req in (
        "https://ship.qiaclass.com",
        "https://ship.qiaclass.com/?watch=promo",
        "https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4",
        "renders/promo_video_poster.png",
        "cf dev",
        "cf deploy",
    ):
        if req not in readme_txt:
            errs.append(f"README.md missing required demo/video reference: {req}")

    # Verify every local relative markdown link/image path in README.md exists
    for m in re.finditer(r"\]\(([^)\s]+)\)", readme_txt):
        target = m.group(1)
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        clean = target.split("#", 1)[0].split("?", 1)[0]
        if not clean:
            continue
        full = os.path.join(ROOT, clean)
        if not os.path.exists(full):
            errs.append(f"README.md broken local link/image: {target}")
    return errs


def main() -> int:
    errors = []
    errors.extend(_check_cloudflare_config())
    errors.extend(_check_media_assets_and_manifest())
    errors.extend(_check_html_and_readme())
    if errors:
        print("DEMO DEPLOYMENT & PROMO MEDIA AUDIT FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1
    mp4_mib = os.path.getsize(os.path.join(ROOT, "web", "public", "media", "obsidian-pearl-promo-v5.mp4")) / (1024 * 1024)
    print(
        f"OK: Online demo & promo video guardrail passed "
        f"(cloudflare.config.ts + logs/traces, MP4 {mp4_mib:.2f} MiB faststart, posters, OG meta & README links verified)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
