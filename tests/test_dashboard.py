import json
import threading
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta

import pytest

from raspberrypi_env_station.config import parse_config
from raspberrypi_env_station.dashboard import PageVersion, downsample, make_server
from raspberrypi_env_station.storage import Storage


@pytest.fixture
def server(tmp_path):
    db = tmp_path / "readings.sqlite"
    storage = Storage(db)
    now = datetime.now(UTC)
    storage.write(now - timedelta(hours=30), "scd4x", {"co2_ppm": 400.0})  # 24 時間より前
    storage.write(now - timedelta(minutes=2), "scd4x", {"co2_ppm": 600.0, "temperature_c": 21.5})
    storage.write(now - timedelta(minutes=1), "scd4x", {"co2_ppm": 650.0})
    storage.close()

    web = tmp_path / "build"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html><title>t</title>", encoding="utf-8")
    (web / "app.js").write_text("export {}", encoding="utf-8")

    config = parse_config(
        {
            "database": str(db),
            "station": {"name": "オフィス", "latitude": 43.06, "longitude": 141.35},
            "dashboard": {
                "offices": [
                    {
                        "name": "札幌",
                        "label": "SAPPORO",
                        "title": "札幌本社",
                        "address": "札幌市中央区",
                        "latitude": 43.06,
                        "longitude": 141.35,
                    },
                    {"name": "東京", "latitude": 35.68, "longitude": 139.77, "zoom": 11},
                ]
            },
        }
    )
    srv = make_server(config, web, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def get(url):
    with urllib.request.urlopen(url) as res:
        return res.status, res.headers["Content-Type"], res.read()


def get_json(url):
    return json.loads(get(url)[2])


def test_config(server):
    body = get_json(f"{server}/api/config")
    assert body["station"] == {"name": "オフィス", "latitude": 43.06, "longitude": 141.35}
    assert body["offices"] == [
        {
            "name": "札幌",
            "label": "SAPPORO",
            "title": "札幌本社",
            "address": "札幌市中央区",
            "latitude": 43.06,
            "longitude": 141.35,
            "zoom": 12,
        },
        {
            "name": "東京",
            "label": "",
            "title": "",
            "address": "",
            "latitude": 35.68,
            "longitude": 139.77,
            "zoom": 11,
        },
    ]


def test_version_changes_when_page_is_rebuilt(tmp_path):
    web = tmp_path / "build"
    web.mkdir()
    index = web / "index.html"
    index.write_text("<!doctype html><title>v1</title>", encoding="utf-8")
    config = parse_config({"database": str(tmp_path / "none.sqlite")})
    srv = make_server(config, web, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/version"
        body = get_json(url)
        assert list(body) == ["version"] and isinstance(body["version"], str)
        first = body["version"]
        assert get_json(url)["version"] == first  # 何も変えなければ同じ
        index.write_text("<!doctype html><title>v2 rebuilt</title>", encoding="utf-8")
        assert get_json(url)["version"] != first
    finally:
        srv.shutdown()
        srv.server_close()


def test_version_changes_with_config(tmp_path):
    web = tmp_path / "build"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html>", encoding="utf-8")
    a = parse_config({"database": str(tmp_path / "none.sqlite")})
    b = parse_config(
        {
            "database": str(tmp_path / "none.sqlite"),
            "dashboard": {"cameras": [{"name": "東京", "youtube_video": "abc"}]},
        }
    )
    assert PageVersion(a, web).get() == PageVersion(a, web).get()
    assert PageVersion(a, web).get() != PageVersion(b, web).get()
    assert PageVersion(a, tmp_path / "none").get()  # ビルドが無くても返す


def test_latest_per_metric(server):
    body = get_json(f"{server}/api/latest")
    assert body["co2_ppm"] == 650.0
    assert body["temperature_c"] == 21.5
    assert body["humidity_pct"] is None


def test_series_limits_to_hours(server):
    body = get_json(f"{server}/api/series?metric=co2_ppm&hours=24")
    assert [v for _, v in body["points"]] == [600.0, 650.0]


@pytest.mark.parametrize(
    "query", ["metric=bogus", "metric=co2_ppm&hours=0", "metric=co2_ppm&hours=x"]
)
def test_series_rejects_bad_query(server, query):
    with pytest.raises(urllib.error.HTTPError) as exc:
        get(f"{server}/api/series?{query}")
    assert exc.value.code == 400


def test_static_files_and_fallback(server):
    status, ctype, _ = get(f"{server}/app.js")
    assert (status, ctype) == (200, "text/javascript")
    assert get(f"{server}/somewhere")[2].startswith(b"<!doctype html>")
    with pytest.raises(urllib.error.HTTPError) as exc:  # web/build の外は読ませない
        get(f"{server}/../../etc/passwd")
    assert exc.value.code == 404


def test_missing_database_returns_empty(tmp_path):
    config = parse_config({"database": str(tmp_path / "none.sqlite")})
    srv = make_server(config, tmp_path, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        assert get_json(f"{base}/api/latest")["co2_ppm"] is None
        assert get_json(f"{base}/api/series?metric=co2_ppm")["points"] == []
        assert get_json(f"{base}/api/config") == {"station": None, "offices": [], "cameras": []}
    finally:
        srv.shutdown()
        srv.server_close()


def test_downsample_averages_chunks():
    points = [(str(i), float(i)) for i in range(10)]
    assert downsample(points, 5) == [("0", 0.5), ("2", 2.5), ("4", 4.5), ("6", 6.5), ("8", 8.5)]
    assert downsample(points, 20) == points


def test_offices_default_to_station(tmp_path):
    config = parse_config(
        {
            "database": str(tmp_path / "none.sqlite"),
            "station": {"name": "オフィス", "latitude": 43.06, "longitude": 141.35},
        }
    )
    srv = make_server(config, tmp_path, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        body = get_json(f"http://127.0.0.1:{srv.server_address[1]}/api/config")
        assert body["offices"] == [
            {
                "name": "オフィス",
                "latitude": 43.06,
                "longitude": 141.35,
                "label": "",
                "title": "",
                "address": "",
                "zoom": 12,
            }
        ]
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.parametrize(
    "offices",
    [
        [{"name": "札幌", "latitude": 143.06, "longitude": 141.35}],  # 緯度が範囲外
        [{"name": "札幌", "latitude": 43.06, "longitude": 141.35, "zoom": 25}],
        [{"name": n, "latitude": 35.0, "longitude": 139.0} for n in "ABC"],  # 3 つ以上
    ],
)
def test_parse_dashboard_rejects_bad_offices(offices):
    with pytest.raises(ValueError):
        parse_config({"dashboard": {"offices": offices}})


def test_parse_cameras():
    cfg = parse_config(
        {
            "dashboard": {
                "cameras": [
                    {"name": "東京", "title": "御茶ノ水", "youtube_channel": "UCabc_-1"},
                    {"name": "札幌", "youtube_video": "RBHsITnIoI0"},
                ]
            }
        }
    )
    tokyo, sapporo = cfg.dashboard.cameras
    assert tokyo.youtube_channel == "UCabc_-1" and tokyo.youtube_video == ""
    assert sapporo.youtube_video == "RBHsITnIoI0" and sapporo.title == ""


@pytest.mark.parametrize(
    "camera",
    [
        {"name": "東京"},  # どちらもない
        {"name": "東京", "youtube_video": "a", "youtube_channel": "b"},  # 両方ある
        {"name": "東京", "youtube_video": "a b"},  # ID に使えない文字
    ],
)
def test_parse_cameras_rejects_bad(camera):
    with pytest.raises(ValueError):
        parse_config({"dashboard": {"cameras": [camera]}})


def test_parse_camera_position():
    cfg = parse_config(
        {
            "dashboard": {
                "cameras": [
                    {
                        "name": "東京",
                        "youtube_video": "abc",
                        "latitude": 35.6995,
                        "longitude": 139.7653,
                    },
                    {"name": "東京", "youtube_video": "def"},  # 位置は書かなくてよい
                ]
            }
        }
    )
    with_pos, without = cfg.dashboard.cameras
    assert (with_pos.latitude, with_pos.longitude) == (35.6995, 139.7653)
    assert without.latitude is None and without.longitude is None


@pytest.mark.parametrize(
    "position",
    [
        {"latitude": 35.7},  # 片方だけ
        {"longitude": 139.7},
        {"latitude": 95, "longitude": 139.7},  # 範囲外
        {"latitude": 35.7, "longitude": 200},
    ],
)
def test_parse_camera_position_rejects_bad(position):
    camera = {"name": "東京", "youtube_video": "abc", **position}
    with pytest.raises(ValueError):
        parse_config({"dashboard": {"cameras": [camera]}})


def test_parse_cameras_limits():
    def cams(*names: str) -> dict:
        return {
            "dashboard": {
                "cameras": [{"name": n, "youtube_video": f"v{i}"} for i, n in enumerate(names)]
            }
        }

    # 拠点ごとに 6 つまで切り替えられる
    assert len(parse_config(cams(*["東京"] * 6, *["札幌"] * 6)).dashboard.cameras) == 12
    with pytest.raises(ValueError):
        parse_config(cams(*["東京"] * 7))  # 1 つの枠に多すぎる
    with pytest.raises(ValueError):
        parse_config(cams("東京", "札幌", "大阪"))  # 枠は 2 つまで
    with pytest.raises(ValueError):
        parse_config(
            {
                "dashboard": {
                    "cameras": [  # 同じ配信を 2 回
                        {"name": "東京", "youtube_video": "abc"},
                        {"name": "東京", "youtube_video": "abc"},
                    ]
                }
            }
        )
