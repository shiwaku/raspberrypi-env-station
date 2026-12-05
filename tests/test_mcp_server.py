import io
import json
import threading
from datetime import UTC, datetime, timedelta

import pytest

from raspberrypi_env_station.aircraft import AircraftCache, FetchResult
from raspberrypi_env_station.config import parse_config
from raspberrypi_env_station.dashboard import make_server
from raspberrypi_env_station.mcp_server import (
    HISTORY_POINTS,
    PROTOCOLS,
    TOOLS,
    Dashboard,
    Server,
    serve,
    thin,
)
from raspberrypi_env_station.storage import Storage


def plane(hex_, lon, lat, alt, vrate, on_ground=False):
    return {
        "hex": hex_,
        "flight": f"JAL{hex_}",
        "reg": None,
        "type": "B763",
        "lon": lon,
        "lat": lat,
        "alt": None if on_ground else alt,
        "onGround": on_ground,
        "gs": 150.0,
        "track": 340.0,
        "vrate": vrate,
        "squawk": None,
        "seenPos": 0.5,
    }


class FakeAdsb:
    quota = None

    def fetch(self, lon, lat):
        return FetchResult(
            "adsb.lol",
            1796002880001,
            [
                plane("far", 139.78, 36.10, 9000, -1000),  # 北へ約 61km
                plane("arr", 139.80, 35.65, 3000, -800),  # 北へ約 11km、降下中
                plane("dep", 139.75, 35.50, 4000, 2000),  # 上昇中
                plane("gnd", 139.78, 35.55, None, None, on_ground=True),
            ],
        )


@pytest.fixture
def url(tmp_path):
    """計測値と飛行機を持った env-dashboard を立てる。"""
    db = tmp_path / "readings.sqlite"
    storage = Storage(db)
    now = datetime.now(UTC)
    for i in range(100):
        storage.write(now - timedelta(minutes=100 - i), "scd4x", {"co2_ppm": 500.0 + i})
    storage.write(now, "scd4x", {"temperature_c": 21.5, "humidity_pct": 40.0})
    storage.close()
    config = parse_config(
        {
            "database": str(db),
            "station": {"name": "オフィス", "latitude": 43.06, "longitude": 141.35},
            "aircraft": {"airports": ["HND"]},
        }
    )
    cache = AircraftCache(config.aircraft, FakeAdsb())  # type: ignore[arg-type]
    cache.refresh()
    srv = make_server(config, tmp_path, "127.0.0.1", 0, aircraft=cache)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def call(url, name, **args):
    """道具を呼んで、(エラーか, 中身) を返す。"""
    reply = Server(Dashboard(url)).handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": args},
        }
    )
    res = reply["result"]
    text = res["content"][0]["text"]
    return res["isError"], (text if res["isError"] else json.loads(text))


def test_initialize_and_list_over_stdio():
    lines = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "ping"},
        {"jsonrpc": "2.0", "id": 4, "method": "resources/list"},
    ]
    stdin = io.StringIO("".join(json.dumps(x) + "\n" for x in lines) + "\nnot json\n")
    stdout = io.StringIO()
    serve(Server(Dashboard("http://127.0.0.1:9")), stdin, stdout)
    replies = [json.loads(x) for x in stdout.getvalue().splitlines()]

    assert [r.get("id") for r in replies] == [1, 2, 3, 4, None]  # 通知には答えない
    init = replies[0]["result"]
    assert init["protocolVersion"] == "2025-06-18"
    assert init["capabilities"] == {"tools": {}}
    tools = replies[1]["result"]["tools"]
    assert [t["name"] for t in tools] == list(TOOLS)
    assert all(t["annotations"]["readOnlyHint"] for t in tools)
    assert replies[2]["result"] == {}
    assert replies[3]["error"]["code"] == -32601
    assert replies[4]["error"]["code"] == -32700


def test_initialize_answers_latest_for_unknown_version():
    reply = Server(Dashboard("http://x")).handle(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "1999"}}
    )
    assert reply["result"]["protocolVersion"] == PROTOCOLS[0]


def test_current_readings(url):
    err, body = call(url, "current_readings")
    assert not err
    assert body["station"]["name"] == "オフィス"
    assert body["latest"]["co2_ppm"] == 599.0
    assert body["latest"]["temperature_c"] == 21.5


def test_reading_history_thins_and_summarizes(url):
    err, body = call(url, "reading_history", metric="co2_ppm", hours=3)
    assert not err
    assert len(body["points"]) == HISTORY_POINTS
    assert body["stats"]["min"]["value"] == 500.0
    assert body["stats"]["max"]["value"] == 599.0
    assert body["stats"]["last"]["value"] == 599.0
    assert body["points"][-1][1] == 599.0


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"metric": "pm25"},
        {"metric": "co2_ppm", "hours": 0},
        {"metric": "co2_ppm", "hours": True},
    ],
)
def test_reading_history_rejects_bad_args(url, args):
    err, text = call(url, "reading_history", **args)
    assert err and ("metric" in text or "hours" in text)


def test_aircraft_sorted_within_radius(url):
    err, body = call(url, "aircraft", airport="hnd")
    assert not err
    assert body["airport"] == "HND" and body["source"] == "adsb.lol"
    assert [a["hex"] for a in body["aircraft"]] == ["dep", "arr"]  # 地上と 61km 先は並べない
    assert body["counts"] == {"total": 3, "onGround": 1, "descending": 1, "climbing": 1}

    err, body = call(url, "aircraft", radius_km=74, include_ground=True)
    assert not err and body["counts"]["total"] == 4
    assert [a["hex"] for a in body["aircraft"]] == ["gnd", "dep", "arr", "far"]


def test_aircraft_rejects_unconfigured_airport(url):
    err, text = call(url, "aircraft", airport="CTS")
    assert err and "HND" in text


def test_disabled_sections(url):
    assert call(url, "transit") == (
        False,
        {"enabled": False, "note": "config.toml に [transit] の設定がない"},
    )
    err, body = call(url, "weather")
    assert not err and body["offices"] == {}


def test_unreachable_dashboard_is_tool_error():
    err, text = call("http://127.0.0.1:9", "current_readings")
    assert err and "届かない" in text


def test_unknown_tool():
    err, text = call("http://127.0.0.1:9", "delete_everything")
    assert err and "知らない道具" in text


def test_thin_keeps_ends():
    pts = list(range(100))
    out = thin(pts, 10)
    assert len(out) == 10 and out[0] == 0 and out[-1] == 99
    assert thin(pts[:5], 10) == pts[:5]


def test_qzss_and_gnss_disabled(url, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # data/gnss/status.json が無い場所
    assert call(url, "qzss") == (
        False,
        {"enabled": False, "note": "config.toml に [qzss] の設定がない"},
    )
    assert call(url, "gnss") == (
        False,
        {"enabled": False, "note": "gnss-relay が受信のようすを書いていない"},
    )


def test_gnss_counts_by_system(url, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    status = tmp_path / "data" / "gnss" / "status.json"
    status.parent.mkdir(parents=True)
    sat = {"elevation": 40, "azimuth": 120}
    body = {
        "updated": "2026-12-05T21:00:00+09:00",
        # 架空の位置（東京駅）
        "fix": {"quality": 1, "label": "単独測位", "latitude": 35.681, "longitude": 139.767},
        "satellites": [
            {**sat, "system": "GPS", "id": "G05", "prn": 5, "snr": 40, "used": True},
            {**sat, "system": "GPS", "id": "G07", "prn": 7, "snr": None, "used": False},
            {**sat, "system": "QZSS", "id": "J02", "prn": 194, "snr": 45, "used": True},
            {**sat, "system": "Galileo", "id": "E11", "prn": 11, "snr": 30, "used": False},
        ],
    }
    status.write_text(json.dumps(body), encoding="utf-8")

    err, out = call(url, "gnss")
    assert not err
    assert out["stale"] is False
    assert out["fix"]["latitude"] == 35.681
    assert out["counts"] == {"visible": 4, "tracked": 3, "used": 2}
    assert out["systems"]["GPS"] == {"tracked": 1, "used": 1, "ids": ["G05", "G07"]}
    assert out["systems"]["QZSS"]["ids"] == ["J02"]
    assert "satellites" not in out
    _, full = call(url, "gnss", include_satellites=True)
    assert len(full["satellites"]) == 4
