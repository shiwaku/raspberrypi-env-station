import json
import threading
import urllib.request

import pytest

from raspberrypi_env_station.cameras import (
    CameraCache,
    CameraState,
    channel_live_url,
    check_camera,
    parse_channel_live,
    parse_watch,
    watch_url,
)
from raspberrypi_env_station.config import Camera, parse_config
from raspberrypi_env_station.dashboard import make_server

CHANNEL = "UCaHr0a1x8zmQ1dxanCeuesA"


def watch_page(title: str, live: bool = True, embed: bool = True) -> str:
    """動画のページの、読むところだけを似せたもの"""
    details = '"liveBroadcastDetails":{"isLiveNow":true}' if live else ""
    return (
        f'<html><head><meta name="title" content="{title}"></head><script>'
        '{"playabilityStatus":{"status":"OK",'
        f'"playableInEmbed":{"true" if embed else "false"}}},{details}}}</script></html>'
    )


def channel_page(video_id: str | None) -> str:
    if video_id is None:  # 配信していなければチャンネルのページになる
        return f'<link rel="canonical" href="https://www.youtube.com/channel/{CHANNEL}">'
    return f'<link rel="canonical" href="https://www.youtube.com/watch?v={video_id}">'


class FakeYouTube:
    """URL ごとに決めたページを返す。呼ばれた URL を覚えておく"""

    def __init__(self, pages: dict[str, str]) -> None:
        self.pages = pages
        self.calls: list[str] = []

    def __call__(self, url: str) -> str:
        self.calls.append(url)
        if url not in self.pages:
            raise OSError(f"つながりません: {url}")
        return self.pages[url]


def cam(**kw) -> Camera:
    base = {"name": "札幌", "title": "大通", "youtube_video": "old", "youtube_channel": CHANNEL}
    return Camera(**{**base, **kw})


def test_parse_watch():
    info = parse_watch(watch_page("札幌ライブカメラ &amp; 大通"))
    assert info.live and info.title == "札幌ライブカメラ & 大通"
    assert not parse_watch(watch_page("x", live=False)).live
    assert not parse_watch(watch_page("x", embed=False)).live  # 埋め込みで再生できない


def test_parse_watch_rejects_unreadable_page():
    with pytest.raises(ValueError):
        parse_watch("<html>同意してください</html>")


def test_parse_channel_live():
    assert parse_channel_live(channel_page("abc_-1")) == "abc_-1"
    assert parse_channel_live(channel_page(None)) is None


def test_live_video_stays():
    yt = FakeYouTube({watch_url("old"): watch_page("札幌 大通")})
    state = check_camera(cam(), CameraState("old"), yt)
    assert (state.video_id, state.status) == ("old", "live")
    assert yt.calls == [watch_url("old")]  # 配信中ならチャンネルは見ない


def test_switches_to_channel_live_when_title_matches():
    yt = FakeYouTube(
        {
            watch_url("old"): watch_page("札幌 大通", live=False),
            channel_live_url(CHANNEL): channel_page("new"),
            watch_url("new"): watch_page("【LIVE】大通公園のライブカメラ"),
        }
    )
    state = check_camera(cam(), CameraState("old"), yt)
    assert (state.video_id, state.status) == ("new", "live")
    # 次からは新しい ID を先に見る
    yt.pages[watch_url("new")] = watch_page("【LIVE】大通公園のライブカメラ")
    yt.calls.clear()
    assert check_camera(cam(), state, yt).video_id == "new"
    assert yt.calls == [watch_url("new")]


def test_ignores_other_live_on_same_channel():
    # ニュースのチャンネルの別の配信には切り替えない
    yt = FakeYouTube(
        {
            watch_url("old"): watch_page("札幌 大通", live=False),
            channel_live_url(CHANNEL): channel_page("news"),
            watch_url("news"): watch_page("最新ニュースまとめ"),
        }
    )
    state = check_camera(cam(), CameraState("old"), yt)
    assert (state.video_id, state.status) == ("old", "offline")


def test_match_keyword_and_previous_title():
    pages = {
        watch_url("old"): watch_page("x", live=False),
        channel_live_url(CHANNEL): channel_page("new"),
        watch_url("new"): watch_page("さっぽろ創世スクエア ライブ"),
    }
    # title（大通）は題名に無いが、match があればそれで選ぶ
    state = check_camera(cam(match="創世スクエア"), CameraState("old"), FakeYouTube(pages))
    assert state.video_id == "new"
    # 前に映していた配信と同じ題名なら選ぶ
    prev = CameraState("old", "live", title="さっぽろ創世スクエア ライブ")
    assert check_camera(cam(), prev, FakeYouTube(pages)).video_id == "new"


def test_offline_without_channel():
    yt = FakeYouTube({watch_url("old"): watch_page("x", live=False)})
    state = check_camera(cam(youtube_channel=""), CameraState("old"), yt)
    assert (state.video_id, state.status) == ("old", "offline")


def test_channel_only_camera():
    yt = FakeYouTube(
        {channel_live_url(CHANNEL): channel_page("now"), watch_url("now"): watch_page("大通")}
    )
    state = check_camera(cam(youtube_video=""), CameraState(""), yt)
    assert (state.video_id, state.status) == ("now", "live")


def test_cache_keeps_last_value_on_error():
    camera = cam()
    yt = FakeYouTube({watch_url("old"): watch_page("大通")})
    cache = CameraCache((camera,), fetch=yt, gap_s=0)
    assert cache.body()["cameras"]["old"]["status"] == "unknown"
    cache.refresh()
    assert cache.body()["cameras"]["old"]["status"] == "live"
    yt.pages.clear()  # つながらなくなった
    cache.refresh()
    body = cache.body()["cameras"]["old"]
    assert body["status"] == "live" and body["video_id"] == "old"
    assert "つながりません" in body["error"]


def test_api_cameras(tmp_path):
    config = parse_config(
        {
            "database": str(tmp_path / "none.sqlite"),
            "dashboard": {"cameras": [{"name": "札幌", "title": "大通", "youtube_video": "old"}]},
        }
    )
    yt = FakeYouTube({watch_url("old"): watch_page("大通", live=False)})
    cameras = CameraCache(config.dashboard.cameras, fetch=yt, gap_s=0)
    cameras.refresh()
    srv = make_server(config, tmp_path, "127.0.0.1", 0, cameras=cameras)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/cameras"
        with urllib.request.urlopen(url) as res:
            body = json.load(res)
        assert body["cameras"]["old"]["status"] == "offline"
        assert body["cameras"]["old"]["video_id"] == "old"
    finally:
        srv.shutdown()
        srv.server_close()
