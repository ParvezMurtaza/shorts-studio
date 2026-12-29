#!/usr/bin/env python3
"""
TRUE ZERO-CLICK Serverless GPU Blender Cycles Worker (Modal.com).

Deploy ONCE from your laptop:
  python -m modal deploy blender/modal_cycles_worker.py

After deploying, every HTTP POST wakes up a cloud T4 GPU automatically, renders
in real Blender 4.2 Cycles, streams back the actual MP4 (or PNG still), and
scales back to $0 when idle — NO opening Google Colab, NO clicking Run!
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
    def render_cutaway_job(
        frames: int = 240,
        samples: int = 48,
        res: str = "1080x1920",
        still: int = -1,
    ) -> bytes:
        ext = "png" if still >= 0 else "mp4"
        out_path = f"/tmp/cycles_out.{ext}"
        cmd = [
            "blender", "--background", "--python", "/app/blender/render_cutaway_cycles.py",
            "--", "--out", out_path, "--frames", str(frames), "--samples", str(samples), "--res", res,
        ]
        if still >= 0:
            cmd += ["--still", str(still)]
        res_proc = subprocess.run(cmd, capture_output=True, text=True)
        if res_proc.returncode != 0 or not Path(out_path).exists():
            err_tail = (res_proc.stderr or "")[-2500:]
            out_tail = (res_proc.stdout or "")[-1500:]
            return {"__error__": True, "code": res_proc.returncode, "stderr": err_tail, "stdout": out_tail}
        return Path(out_path).read_bytes()

    @app.function(image=blender_image, gpu="T4", timeout=900)
    @modal.fastapi_endpoint(method="POST")
    def webhook(payload: dict):
        from fastapi.responses import JSONResponse, Response

        frames = int(payload.get("frames", 240))
        samples = int(payload.get("samples", 48))
        res = str(payload.get("res", "1080x1920"))
        still = int(payload.get("still", -1))
        return_video = bool(payload.get("return_video", True))

        data = render_cutaway_job.remote(frames=frames, samples=samples, res=res, still=still)
        if isinstance(data, dict) and data.get("__error__"):
            return JSONResponse(status_code=500, content=data)
        if not return_video:
            return {"ok": True, "bytes": len(data), "still": still}

        media_type = "image/png" if still >= 0 else "video/mp4"
        filename = "cycles_still.png" if still >= 0 else "cycles_short.mp4"
        return Response(
            content=data,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
else:
    if __name__ == "__main__":
        print("Install Modal first: pip install modal && python -m modal setup && python -m modal deploy blender/modal_cycles_worker.py")
