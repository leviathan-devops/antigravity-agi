#!/usr/bin/env python3
"""Reusable 1080p 24fps Illustrate Renderer with Mechanical Anti-Recycle Guard.

Refuses to render if a non-Epoch-Seal visualization recycles Epoch Seal's 3D
Voronoi sphere / 512K rings / 3 vault pillars geometry.
"""
import argparse
import base64
import functools
import http.server
import re
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

CHROME_BIN = "~/.local/bin/google-chrome-stable"

# Mechanical anti-recycle signatures from Epoch Seal Compaction #9 scene
RECYCLED_EPOCH_SEAL_PATTERNS = [
    r"\bbaseCorePos\b",
    r"\bseedMesh\b",
    r"\bvaultMeshes\b",
    r"\bmindGroup\b",
    r"512K\s+Containment",
    r"Voronoi\s+Mind\s+Core",
    r"COMPACTION\s+#9",
    r"ILLUSTRATE_SHELL_UNIMPLEMENTED",
]


def enforce_anti_recycle_guard(html_path: Path, allow_epoch_seal: bool = False) -> None:
    text = html_path.read_text(encoding="utf-8", errors="replace")
    if "ILLUSTRATE_SHELL_UNIMPLEMENTED" in text:
        print(f"REFUSED [EXIT=2]: {html_path.name} still contains unimplemented ascii_shell.html stub!", file=sys.stderr)
        sys.exit(2)
    if allow_epoch_seal:
        return
    hits = [pat for pat in RECYCLED_EPOCH_SEAL_PATTERNS if re.search(pat, text)]
    if hits:
        print(
            f"REFUSED [EXIT=2] ILLUSTRATE_SCENE_RECYCLE_BLOCKED: {html_path.name} contains recycled Epoch Seal "
            f"3D geometry signatures ({', '.join(hits)}). Build original subject-specific 3D/2D geometry matching "
            f"the actual system under the hood — never copy-paste another system's scene.",
            file=sys.stderr,
        )
        sys.exit(2)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_server(work_dir: Path):
    srv = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(work_dir)))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


def default_audio_filter(dur: float) -> str:
    L = (
        "0.032*(sin(2*PI*55*t)+0.42*sin(2*PI*110*t)+0.18*sin(2*PI*164.81*t))*(0.84+0.16*sin(2*PI*0.35*t))"
        "+0.022*(sin(2*PI*82.4*t)+0.35*sin(2*PI*246.94*t))*(0.78+0.22*sin(2*PI*0.75*t))"
    )
    R = (
        "0.032*(sin(2*PI*55.25*t)+0.42*sin(2*PI*110.35*t)+0.18*sin(2*PI*165.1*t))*(0.84+0.16*cos(2*PI*0.35*t))"
        "+0.022*(sin(2*PI*82.65*t)+0.35*sin(2*PI*247.3*t))*(0.78+0.22*cos(2*PI*0.75*t))"
    )
    return f"aevalsrc='{L}|{R}':s=48000:d={dur:.2f}"


def main():
    ap = argparse.ArgumentParser(description="Render 1080p 24fps pure-code under-the-hood illustration video.")
    ap.add_argument("--html", required=True, help="Path to custom subject HTML file")
    ap.add_argument("--out", required=True, help="Destination .mp4 path")
    ap.add_argument("--duration", type=float, default=72.0, help="Duration in seconds")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--preview-times", default="4,16,28,40,52,64", help="Comma-separated preview timestamps")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--allow-epoch-seal", action="store_true", help="Only when illustrating Epoch Seal itself")
    args = ap.parse_args()

    html_path = Path(args.html).resolve()
    out_mp4 = Path(args.out).resolve()
    work_dir = html_path.parent
    preview_dir = work_dir / "preview"
    verify_dir = work_dir / "verify"

    enforce_anti_recycle_guard(html_path, allow_epoch_seal=args.allow_epoch_seal)

    sample_ts = [float(x.strip()) for x in args.preview_times.split(",") if x.strip()]
    srv, port = start_server(work_dir)
    url = f"http://127.0.0.1:{port}/{html_path.name}?deterministic=1"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=CHROME_BIN,
                headless=True,
                args=["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox", "--disable-dev-shm-usage"],
            )
            context = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
            page = context.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.goto(url, wait_until="networkidle")
            page.wait_for_function("() => typeof window.__renderAt === 'function'", timeout=15000)
            cdp = context.new_cdp_session(page)

            if args.preview:
                preview_dir.mkdir(parents=True, exist_ok=True)
                t0 = time.monotonic()
                for idx, ts in enumerate(sample_ts, 1):
                    page.evaluate("(t) => window.__renderAt(t)", ts)
                    res = cdp.send("Page.captureScreenshot", {"format": "png"})
                    fp = preview_dir / f"p{idx}_{ts:.1f}s.png"
                    fp.write_bytes(base64.b64decode(res["data"]))
                    print(f"PREVIEW p{idx} (t={ts:.1f}s) -> {fp} ({fp.stat().st_size} B)")
                print(f"{len(sample_ts)} previews in {time.monotonic()-t0:.2f}s | errors={errs}")
                if errs:
                    sys.exit(1)

            if args.full:
                out_mp4.parent.mkdir(parents=True, exist_ok=True)
                verify_dir.mkdir(parents=True, exist_ok=True)
                total_frames = int(round(args.duration * args.fps))
                ff_cmd = [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(args.fps), "-i", "pipe:0",
                    "-f", "lavfi", "-i", default_audio_filter(args.duration),
                    "-af", f"lowpass=f=2400,afade=t=in:st=0:d=1.2,afade=t=out:st={max(0.1, args.duration-2.2):.2f}:d=2.2",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(args.fps),
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest",
                    str(out_mp4),
                ]
                proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                t0 = time.monotonic()
                for k in range(total_frames):
                    ts = k / args.fps
                    page.evaluate("(t) => window.__renderAt(t)", ts)
                    shot = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 92})
                    proc.stdin.write(base64.b64decode(shot["data"]))
                    if (k + 1) % 300 == 0 or k == total_frames - 1:
                        el = time.monotonic() - t0
                        print(f"Encoded {k+1}/{total_frames} (t={ts:.1f}s) in {el:.1f}s ({(k+1)/el:.1f} fps)", flush=True)
                proc.stdin.close()
                err = proc.stderr.read()
                rc = proc.wait()
                if rc != 0:
                    raise RuntimeError(f"ffmpeg failed ({rc}): {err.decode('utf-8', 'replace')}")
                probe = subprocess.check_output([
                    "ffprobe", "-v", "error", "-show_entries",
                    "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,sample_rate,channels",
                    "-of", "default=noprint_wrappers=1", str(out_mp4),
                ], text=True)
                print("=== FINAL MP4 FFPROBE ===\n" + probe)
                for idx, ts in enumerate(sample_ts, 1):
                    fp = verify_dir / f"f{idx}.png"
                    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{ts:.2f}", "-i", str(out_mp4), "-frames:v", "1", str(fp)], check=True)
                    print(f"KEYFRAME {idx} ({ts:.1f}s) -> {fp} ({fp.stat().st_size} B)")

            context.close()
            browser.close()
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
