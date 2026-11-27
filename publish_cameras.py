import asyncio, json, urllib.request
from livekit import rtc

W, H = 640, 480
CAMERAS = [
    ("top", "Astra Pro HD Camera", "30.000030"),
    ("wrist", "icspring camera", "30"),
]

def get_station_invite(label: str) -> tuple[str, str, str]:
    req = urllib.request.Request(
        "http://127.0.0.1:8792/media/camera-access",
        data=json.dumps({"label": label}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        access = json.loads(resp.read().decode("utf-8"))
    return access["camera_name"], access["server_url"], access["token"]

async def pump_frames(proc: asyncio.subprocess.Process, source: rtc.VideoSource, cam_name: str):
    frame_bytes = W * H * 3 // 2
    try:
        while True:
            buf = await proc.stdout.readexactly(frame_bytes)
            source.capture_frame(rtc.VideoFrame(W, H, rtc.VideoBufferType.NV12, buf))
    except asyncio.IncompleteReadError:
        err = (await proc.stderr.read()).decode("utf-8", errors="ignore")
        print(f"Stream ended for {cam_name}:\n{err}")

async def stream_camera(label: str, dev_name: str, in_fps: str, delay: float = 0.0):
    if delay:
        await asyncio.sleep(delay)
    cam_name, url, token = get_station_invite(label)

    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-loglevel", "error",
        "-fflags", "nobuffer", "-flags", "low_delay",
        "-f", "avfoundation",
        "-framerate", in_fps, "-video_size", f"{W}x{H}",
        "-i", f"{dev_name}:none",
        "-vf", "fps=15", "-f", "rawvideo", "-pix_fmt", "nv12", "-",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    source = rtc.VideoSource(W, H)
    pump_task = asyncio.create_task(pump_frames(proc, source, cam_name))
    await asyncio.sleep(0.5)

    room = rtc.Room()
    await room.connect(url, token)
    track = rtc.LocalVideoTrack.create_video_track("camera", source)
    opts = rtc.TrackPublishOptions(
        source=rtc.TrackSource.SOURCE_CAMERA,
        simulcast=False,
        video_encoding=rtc.VideoEncoding(max_bitrate=1_200_000, max_framerate=15),
    )
    await room.local_participant.publish_track(track, opts)
    print(f"Published '{dev_name}' as '{cam_name}' (15 fps)")
    await pump_task

async def main():
    await asyncio.gather(*(stream_camera(lbl, name, fps, i * 0.5) for i, (lbl, name, fps) in enumerate(CAMERAS)))

asyncio.run(main())
