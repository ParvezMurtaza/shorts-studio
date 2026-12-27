#!/usr/bin/env python3
import http.server, os, socketserver, subprocess, sys, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.resolve()
os.chdir(ROOT)

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json"}
    def log_message(self, *a): pass

def start_server():
    httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "stills"
    httpd, port = start_server()
    with sync_playwright() as p:
        launch_opts = {"args": ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--no-sandbox"]}
        if Path("/usr/bin/google-chrome").exists():
            launch_opts["executable_path"] = "/usr/bin/google-chrome"
        b = p.chromium.launch(**launch_opts)
        page = b.new_page(viewport={"width": 720, "height": 1280})
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_function("() => window.ready === true && window.renderAt", timeout=60000)
        dur = float(page.evaluate("() => window.DURATION"))
        print(f"Ballistic VFX engine ready! DURATION={dur:.2f}s errors={len(errs)}")
        if errs: print("Errors:", errs[:5])

        if mode == "stills":
            out = ROOT / "stills"; out.mkdir(exist_ok=True)
            for ts in [0.48, 3.8, 7.28, 11.45, 15.5, 19.15]:
                t0 = time.time()
                page.evaluate("(t)=>window.renderAt(t)", ts)
                f = out / f"s_{ts:05.2f}.png"
                page.screenshot(path=str(f), clip={"x":0,"y":0,"width":720,"height":1280}, type="png")
                print(f"  still {ts:5.2f}s -> {f.name} ({(time.time()-t0)*1000:.0f} ms)")
        else:
            fps = int(sys.argv[2]) if len(sys.argv) > 2 else 18
            out_mp4 = Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / "silent.mp4"
            n_frames = int(dur * fps)
            print(f"Rendering {n_frames} frames @ {fps} fps -> {out_mp4}")
            ff = subprocess.Popen([
                "ffmpeg", "-y", "-v", "error", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "png", "-i", "-",
                "-vf", "scale=1080:1920:flags=lanczos", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", str(out_mp4)
            ], stdin=subprocess.PIPE)
            t0 = time.time()
            for n in range(n_frames):
                page.evaluate("(t)=>window.renderAt(t)", n / fps)
                ff.stdin.write(page.screenshot(clip={"x":0,"y":0,"width":720,"height":1280}, type="png"))
                if n % 40 == 0 or n == n_frames - 1:
                    el = time.time() - t0
                    print(f"  frame {n+1}/{n_frames} ({(n+1)/n_frames*100:.1f}%) · {(el/(n+1))*1000:.0f} ms/frame · elapsed {el:.1f}s", flush=True)
            ff.stdin.close(); ff.wait()
            print(f"Silent MP4 ready: {out_mp4} ({out_mp4.stat().st_size/1048576:.2f} MB)")
        b.close()
    httpd.shutdown()

if __name__ == "__main__":
    main()
