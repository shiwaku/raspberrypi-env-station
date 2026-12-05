"""ライブカメラ（YouTube のライブ配信）がいま映っているかを調べる。

YouTube の配信は、やり直すと動画 ID が変わる。設定の ID のままだと表示板に「再生できません」と
出たままになるので、env-dashboard の中で 10 分ごとに配信のページを見て、次のようにする。

1. いま使っている動画 ID（はじめは設定の youtube_video）が配信中で、埋め込みで再生できればそのまま
2. 配信が終わっていて youtube_channel があれば、そのチャンネルのいまの配信（/channel/UC…/live）を
   調べ、題名が合えば、その動画 ID に切り替える。ニュースのチャンネルは同時にいくつも配信するので、
   題名に match（無ければ title）を含むか、前に映していた配信と同じ題名のときだけ使う
3. どれも配信中でなければ「配信停止中」にする

取れなかったとき（ネットにつながらないなど）は前の値を残す。
YouTube には一般的なブラウザーの User-Agent と、同意画面を出さないための Cookie だけを送る。
"""

import html
import logging
import re
import threading
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, Literal

from raspberrypi_env_station.config import Camera

log = logging.getLogger("raspberrypi_env_station.cameras")

INTERVAL_S = 600  # 10 分ごとに見る
GAP_S = 1.0  # 1 本ずつ間をあけて取る（YouTube に負荷をかけない）
TIMEOUT_S = 20
MAX_BYTES = 4_000_000  # 配信のページは 1MB 前後
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0 Safari/537.36"
    ),
    "Accept-Language": "ja,en;q=0.8",
    "Cookie": "CONSENT=YES+1; SOCS=CAI",  # EU などで出る同意画面を飛ばす
}

Status = Literal["live", "offline", "unknown"]
Fetch = Callable[[str], str]


def camera_id(c: Camera) -> str:
    """設定に書いた ID（動画 ID か、無ければチャンネル ID）。画面と同じ見分け方"""
    return c.youtube_video or c.youtube_channel


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def channel_live_url(channel_id: str) -> str:
    return f"https://www.youtube.com/channel/{channel_id}/live"


def http_get(url: str) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as res:
        return res.read(MAX_BYTES).decode("utf-8", errors="replace")


@dataclass(frozen=True)
class VideoInfo:
    live: bool  # 配信中で、埋め込みで再生できる
    title: str


_STATUS = re.compile(r'"playabilityStatus":\s*\{\s*"status":\s*"([A-Z_]+)"')
_LIVE = re.compile(r'"isLiveNow":\s*true')
_EMBED = re.compile(r'"playableInEmbed":\s*true')
_TITLE = re.compile(r'<meta name="title" content="([^"]*)"')
_CANONICAL = re.compile(
    r'<link rel="canonical" href="https://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]+)"'
)


def parse_watch(page: str) -> VideoInfo:
    """動画のページから、配信中か（埋め込みで再生できるか）と題名を読む。読めなければ ValueError"""
    if not _STATUS.search(page):
        raise ValueError("動画のページを読めませんでした")
    live = bool(_LIVE.search(page) and _EMBED.search(page))
    m = _TITLE.search(page)
    return VideoInfo(live=live, title=html.unescape(m.group(1)) if m else "")


def parse_channel_live(page: str) -> str | None:
    """チャンネルの /live のページから、いまの配信の動画 ID を読む。配信していなければ None"""
    m = _CANONICAL.search(page)
    return m.group(1) if m else None


def title_matches(camera: Camera, title: str, last_title: str) -> bool:
    """チャンネルのいまの配信を、このカメラの代わりに使ってよいか。

    題名に match（無ければ title）を含むか、前に映していた配信と同じ題名ならよい。
    match も title も無ければ、チャンネルのいまの配信をそのまま使う
    """
    if last_title and title == last_title:
        return True
    key = (camera.match or camera.title).casefold()
    return not key or key in title.casefold()


@dataclass(frozen=True)
class CameraState:
    video_id: str  # 画面の埋め込みに使う動画 ID。分からなければ ""
    status: Status = "unknown"
    checked_at: float | None = None  # time.time()
    error: str | None = None  # 最後に調べられなかった理由。前の値は残っている
    title: str = ""  # 最後に配信中だったときの題名


def check_camera(camera: Camera, prev: CameraState, fetch: Fetch) -> CameraState:
    """カメラの配信がいま映っているかを調べる。取れなければ例外を出す（呼ぶ側で前の値を残す）"""
    now = time.time()
    tried = list(dict.fromkeys(v for v in (prev.video_id, camera.youtube_video) if v))
    for vid in tried:
        info = parse_watch(fetch(watch_url(vid)))
        if info.live:
            return CameraState(vid, "live", now, None, info.title)
    if camera.youtube_channel:
        found = parse_channel_live(fetch(channel_live_url(camera.youtube_channel)))
        if found and found not in tried:
            info = parse_watch(fetch(watch_url(found)))
            if info.live and title_matches(camera, info.title, prev.title):
                log.info("%s の配信が %s に変わりました: %s", camera.title, found, info.title)
                return CameraState(found, "live", now, None, info.title)
    return CameraState(prev.video_id, "offline", now, None, prev.title)


class CameraCache:
    """interval_s ごとにカメラの配信を調べて、いま使う動画 ID と映っているかを持っておく。"""

    def __init__(
        self,
        cameras: tuple[Camera, ...],
        fetch: Fetch | None = None,
        interval_s: float = INTERVAL_S,
        gap_s: float = GAP_S,
    ) -> None:
        self.cameras = cameras
        self.fetch = fetch or http_get
        self.interval_s = interval_s
        self.gap_s = gap_s
        self._lock = threading.Lock()
        self._states = {camera_id(c): CameraState(c.youtube_video) for c in cameras}
        self._stop = threading.Event()

    def state(self, cid: str) -> CameraState | None:
        with self._lock:
            return self._states.get(cid)

    def refresh(self) -> None:
        for i, camera in enumerate(self.cameras):
            if i and self._stop.wait(self.gap_s):
                return
            cid = camera_id(camera)
            prev = self.state(cid) or CameraState(camera.youtube_video)
            try:
                new = check_camera(camera, prev, self.fetch)
            except Exception as e:  # 取れなかったときは前の値を残し、エラーだけ記録する
                log.warning("%s のカメラを調べられませんでした: %s", camera.title or cid, e)
                new = replace(prev, error=str(e))
            with self._lock:
                self._states[cid] = new

    def body(self) -> dict[str, Any]:
        """/api/cameras の中身。設定に書いた ID ごとに、いま使う動画 ID と映っているか"""
        with self._lock:
            states = dict(self._states)
        return {
            "cameras": {
                cid: {
                    "video_id": s.video_id,
                    "status": s.status,
                    "checked_at": (
                        datetime.fromtimestamp(s.checked_at, UTC).isoformat()
                        if s.checked_at
                        else None
                    ),
                    "error": s.error,
                }
                for cid, s in states.items()
            }
        }

    def start(self) -> None:
        def loop() -> None:
            while not self._stop.is_set():
                self.refresh()
                self._stop.wait(self.interval_s)

        threading.Thread(target=loop, name="cameras", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
