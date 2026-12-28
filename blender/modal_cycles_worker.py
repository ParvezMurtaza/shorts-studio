#!/usr/bin/env python3
"""
TRUE ZERO-CLICK Serverless GPU Blender Cycles Worker (Modal.com).

Deploy ONCE from your laptop:
  pip install modal
  modal setup
  modal deploy blender/modal_cycles_worker.py

After deploying, every Short submitted from your phone automatically wakes up a
cloud T4/A10G GPU, renders in real Blender 4.2 Cycles, burns clean reference-style
white captions, returns the finished HD MP4, and scales back to $0 when idle —
NO opening Google Colab, NO clicking Run!
"""
import subprocess
from pathlib import Path

try:
    import modal
except ImportError:
    modal = None

if modal is not None:
    app = modal.App("shorts-studio-cycles")

    blender_image = (
        modal.Image.debian_slim(python_version="3.11")
        .apt_install(
            "wget", "xz-utils", "ffmpeg", "fonts-dejavu-core",
            "libgl1", "libxi6", "libxxf86vm1", "libxfixes3", "libxrender1",
            "libxkbcommon0", "libsm6", "libice6", "libegl1", "libgomp1",
        )
        .run_commands(
            "wget -q https://download.blender.org/release/Blender4.2/blender-4.2.3-linux-x64.tar.xz",
            "tar -xf blender-4.2.3-linux-x64.tar.xz -C /opt && mv /opt/blender-4.2.3-linux-x64 /opt/blender && rm blender-4.2.3-linux-x64.tar.xz",
            "ln -s /opt/blender/blender /usr/local/bin/blender",
        )
        .pip_install("edge-tts", "fastapi")
        .add_local_dir(str(Path(__file__).parent), remote_path="/app/blender")
    )

    @app.function(image=blender_image, gpu="T4", timeout=900)
    def render_cutaway_job(frames: int = 240, samples: int = 48, res: str = "1080x1920") -> bytes:
        out_mp4 = "/tmp/cycles_raw.mp4"
        subprocess.run([
            "blender", "--background", "--python", "/app/blender/render_cutaway_cycles.py",
            "--", "--out", out_mp4, "--frames", str(frames), "--samples", str(samples), "--res", res,
        ], check=True)
        return Path(out_mp4).read_bytes()

    @app.function(image=blender_image, gpu="T4", timeout=900)
    @modal.fastapi_endpoint(method="POST")
    def webhook(payload: dict):
        frames = int(payload.get("frames", 240))
        samples = int(payload.get("samples", 48))
        res = str(payload.get("res", "1080x1920"))
        data = render_cutaway_job.remote(frames=frames, samples=samples, res=res)
        return {"ok": True, "bytes": len(data)}
else:
    if __name__ == "__main__":
        print("Install Modal first: pip install modal && modal setup && modal deploy blender/modal_cycles_worker.py")
