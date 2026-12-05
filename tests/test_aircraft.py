import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from raspberrypi_env_station.aircraft import (
    LOL_RESERVE,
    AdsbClient,
    AircraftCache,
    AircraftConfig,
    FetchResult,
    Quota,
    normalize,
)
from raspberrypi_env_station.config import parse_config
from raspberrypi_env_station.dashboard import make_server

# adsb.lol の実データ（2026-11-29）と同じ形の例
RAW_AIRBORNE = {
    "hex": "861e9a",
    "flight": "JAL257  ",
    "r": "JA612J",
    "t": "B763",
    "lon": 139.146309,
    "lat": 35.665329,
    "alt_baro": 5775,
    "gs": 252.1,
    "track": 316.47,
    "baro_rate": -704,
    "squawk": "2153",
    "seen_pos": 0.4,
}
RAW_GROUND = {
    "hex": "84cf05",
    "lon": 139.78,
    "lat": 35.55,
    "alt_baro": "ground",
    "true_heading": 340.0,
    "geom_rate": 0,
}


def test_normalize_airborne():
    a = normalize(RAW_AIRBORNE)
    assert a is not None
    assert (a["hex"], a["flight"], a["reg"], a["type"]) == ("861e9a", "JAL257", "JA612J", "B763")
    assert (a["alt"], a["onGround"], a["vrate"], a["seenPos"]) == (5775, False, -704, 0.4)


def test_normalize_ground_falls_back_to_heading_and_geom_rate():
    a = normalize(RAW_GROUND)
    assert a is not None
    assert (a["alt"], a["onGround"], a["track"], a["vrate"]) == (None, True, 340.0, 0)
    assert a["flight"] is None and a["reg"] is None


@pytest.mark.parametrize("missing", ["hex", "lon", "lat"])
def test_normalize_skips_without_position_or_hex(missing):
    assert normalize({k: v for k, v in RAW_AIRBORNE.items() if k != missing}) is None


class StubClient(AdsbClient):
    """HTTP の代わりに、取得元ごとに決めた応答を返す。"""

    def __init__(self, primary="adsb.lol", lol=None, fi=None):
        super().__init__(primary)
        self.responses = {"api.adsb.lol": lol, "opendata.adsb.fi": fi}
        self.calls = []

    def _get(self, url):
        host = url.split("/")[2]
        self.calls.append(host)
        resp = self.responses[host]
        if resp is None:
            raise urllib.error.URLError("unreachable")
        return resp


LOL_OK = (
    200,
    {
        "X-RateLimit-Remaining": "499",
        "X-RateLimit-Limit": "500, 500;w=86400",
        "X-RateLimit-Reset": "3600",
    },
    {"now": 1796002880001, "ac": [RAW_AIRBORNE, {"hex": "nopos"}]},
)
FI_OK = (200, {}, {"now": 1796002880, "aircraft": [RAW_GROUND]})


def test_fetch_prefers_adsb_lol_and_records_quota():
    client = StubClient(lol=LOL_OK, fi=FI_OK)
    r = client.fetch(139.78, 35.55)
    assert r.source == "adsb.lol" and [a["hex"] for a in r.aircraft] == ["861e9a"]
    assert client.quota is not None and (client.quota.remaining, client.quota.limit) == (499, 500)
    assert client.calls == ["api.adsb.lol"]


def test_fetch_switches_to_adsb_fi_when_quota_is_low():
    client = StubClient(lol=LOL_OK, fi=FI_OK)
    client.quota = Quota(LOL_RESERVE, 500, time.time() + 3600)
    r = client.fetch(139.78, 35.55)
    assert r.source == "adsb.fi" and client.calls == ["opendata.adsb.fi"]
    assert r.now_ms == 1796002880000  # 秒をミリ秒にする


def test_quota_comes_back_after_reset():
    client = StubClient(lol=LOL_OK, fi=FI_OK)
    client.quota = Quota(0, 500, time.time() - 1)
    assert client.fetch(139.78, 35.55).source == "adsb.lol"


def test_429_blocks_adsb_lol_until_reset():
    client = StubClient(lol=(429, {"X-RateLimit-Reset": "600"}, None), fi=FI_OK)
    assert client.fetch(139.78, 35.55).source == "adsb.fi"
    assert client.quota is not None and client.quota.remaining == 0
    client.calls.clear()
    client.fetch(139.78, 35.55)
    assert client.calls == ["opendata.adsb.fi"]  # 上限が戻るまで adsb.lol に行かない


def test_fetch_raises_when_both_fail():
    client = StubClient(lol=(503, {}, None), fi=None)
    with pytest.raises(RuntimeError, match="adsb.lol: HTTP 503"):
        client.fetch(139.78, 35.55)


class FakeAdsb:
    def __init__(self, fail=False):
        self.fail = fail
        self.quota = None
        self.calls = []

    def fetch(self, lon, lat):
        self.calls.append((lon, lat))
        if self.fail:
            raise RuntimeError("adsb.lol: HTTP 503 / adsb.fi: HTTP 503")
        return FetchResult("adsb.lol", 1796002880001, [normalize(RAW_AIRBORNE)])


def test_refresh_keeps_last_values_on_error():
    cache = AircraftCache(AircraftConfig(airports=("HND", "CTS")), FakeAdsb())  # type: ignore[arg-type]
    cache.refresh()
    first = cache.snapshot("HND")
    assert first is not None and first.error is None and len(first.aircraft) == 1
    assert len(cache.client.calls) == 2  # type: ignore[attr-defined]
    cache.client = FakeAdsb(fail=True)  # type: ignore[assignment]
    cache.refresh()
    second = cache.snapshot("HND")
    assert second is not None
    assert second.aircraft == first.aircraft and second.fetched_at == first.fetched_at
    assert "503" in (second.error or "")


@pytest.mark.parametrize(
    "aircraft",
    [
        {"airports": ["NRT"]},
        {"airports": ["HND", "HND"]},
        {"airports": ["HND"], "primary": "adsbexchange"},
        {"airports": ["HND"], "interval_s": 5},
    ],
)
def test_parse_aircraft_rejects_bad_values(aircraft):
    with pytest.raises(ValueError):
        parse_config({"aircraft": aircraft})


def test_parse_aircraft():
    cfg = parse_config({"aircraft": {"airports": ["hnd", "cts"]}}).aircraft
    assert cfg.airports == ("HND", "CTS") and cfg.enabled
    assert (cfg.primary, cfg.interval_s) == ("adsb.lol", 30)
    assert not parse_config({}).aircraft.enabled


def _get_json(srv, path):
    url = f"http://127.0.0.1:{srv.server_address[1]}{path}"
    try:
        with urllib.request.urlopen(url) as res:
            return res.status, json.load(res)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def test_api_aircraft(tmp_path):
    config = parse_config(
        {"database": str(tmp_path / "none.sqlite"), "aircraft": {"airports": ["HND"]}}
    )
    cache = AircraftCache(config.aircraft, FakeAdsb())  # type: ignore[arg-type]
    cache.refresh()
    srv = make_server(config, tmp_path, "127.0.0.1", 0, aircraft=cache)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert _get_json(srv, "/api/aircraft") == (
            200,
            {"enabled": True, "airports": ["HND"], "interval_s": 30},
        )
        status, body = _get_json(srv, "/api/aircraft/hnd")
        assert status == 200
        assert (body["airport"], body["source"], body["now"]) == ("HND", "adsb.lol", 1796002880001)
        assert body["fetchedAt"] is not None and body["error"] is None
        assert body["aircraft"][0]["onGround"] is False
        assert _get_json(srv, "/api/aircraft/CTS")[0] == 404  # 設定していない空港
    finally:
        srv.shutdown()
        srv.server_close()


def test_api_aircraft_index_has_interval(tmp_path):
    config = parse_config(
        {
            "database": str(tmp_path / "none.sqlite"),
            "aircraft": {"airports": ["HND", "CTS"], "interval_s": 350},
        }
    )
    cache = AircraftCache(config.aircraft, FakeAdsb())  # type: ignore[arg-type]
    srv = make_server(config, tmp_path, "127.0.0.1", 0, aircraft=cache)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        status, body = _get_json(srv, "/api/aircraft")
        assert status == 200
        assert body["interval_s"] == 350  # 画面はこの間隔に合わせて「受信なし」の判定を変える
    finally:
        srv.shutdown()
        srv.server_close()


def test_api_aircraft_disabled(tmp_path):
    config = parse_config({"database": str(tmp_path / "none.sqlite")})
    srv = make_server(config, tmp_path, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert _get_json(srv, "/api/aircraft") == (200, {"enabled": False})
        assert _get_json(srv, "/api/aircraft/HND")[0] == 404
    finally:
        srv.shutdown()
        srv.server_close()
