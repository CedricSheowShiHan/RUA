import asyncio, json, subprocess, urllib.parse, urllib.request
from livekit import rtc

W, H = 640, 480

def get_station_invite(label: str = "top") -> tuple[str, str]:
    req = urllib.request.Request(
        "http://127.0.0.1:8792/viewer/api/phone-invites",
        data=json.dumps({"label": label}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        invite = json.loads(resp.read().decode("utf-8"))
    print("Invite payload:", invite)

    # Extract LiveKit URL and token from top-level fields or URL query params
    invite_url = invite.get("url") or invite.get("invite_url") or ""
    parsed = urllib.parse.urlparse(invite_url)
    params = urllib.parse.parse_qs(parsed.query)

    url = (
        invite.get("server_url")
        or invite.get("livekit_url")
        or (params.get("url") or params.get("serverUrl") or [None])[0]
        or "ws://127.0.0.1:7880"
    )
    token = (
        invite.get("token")
        or invite.get("access_token")
        or (params.get("token") or [None])[0]
    )
    if not token:
        raise RuntimeError(f"Could not locate token in invite payload: {invite}")
    return url, token

async def main():
    url, token = get_station_invite("top")
    room = rtc.Room()
    await room.connect(url, token)
    print(f"Connected to room '{room.name}' as '{room.local_participant.identity}'")

    source = rtc.VideoSource(W, H)
    track = rtc.LocalVideoTrack.create_video_track("top", source)
    await room.local_participant.publish_track(track)

    proc = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-f", "avfoundation",
         "-pixel_format", "nv12", "-framerate", "30", "-video_size", f"{W}x{H}",
         "-i", "2", "-f", "rawvideo", "-pix_fmt", "nv12", "-"],
        stdout=subprocess.PIPE,
    )
    frame_bytes = W * H * 3 // 2
    loop = asyncio.get_running_loop()
    while True:
        buf = await loop.run_in_executor(None, proc.stdout.read, frame_bytes)
        if len(buf) < frame_bytes:
            break
        source.capture_frame(rtc.VideoFrame(W, H, rtc.VideoBufferType.NV12, buf))

asyncio.run(main())
