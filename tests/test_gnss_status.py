import json
from functools import reduce

from raspberrypi_env_station.gnss_status import (
    GnssTracker,
    StatusWriter,
    checksum_ok,
    gnss_body,
    label,
    satellite_id,
)


def nmea(body: str) -> bytes:
    """チェックサムを付けた NMEA の 1 行（位置は架空の値を使う）。"""
    cs = reduce(lambda a, c: a ^ ord(c), body, 0)
    return f"${body}*{cs:02X}\r\n".encode()


# 東京駅あたりの架空の位置
GGA = nmea("GNGGA,031500.00,3540.8100,N,13946.0200,E,2,12,0.50,10.0,M,38.8,M,,")
GSV_GPS = nmea("GPGSV,1,1,03,01,25,066,26,02,08,080,36,50,46,201,34,1")
GSV_QZSS = nmea("GQGSV,1,1,03,02,62,179,41,03,86,271,32,07,46,201,31,1")
GSV_QZSS_NO_SNR = nmea("GQGSV,1,1,02,04,28,171,,08,24,243,,0")
GSA_GPS = nmea("GNGSA,A,3,01,02,,,,,,,,,,,0.93,0.52,0.77,1")


def test_checksum():
    assert checksum_ok(GGA.decode().strip())
    assert not checksum_ok("$GNGGA,1,2,3*00")
    assert not checksum_ok("GNGGA,1,2,3")


def test_satellite_ids():
    assert satellite_id("GPS", 5) == ("GPS", 5)
    assert satellite_id("GPS", 50) == ("SBAS", 137)  # MSAS（みちびき 3 号機から）
    assert satellite_id("QZSS", 2) == ("QZSS", 194)
    assert satellite_id("GLONASS", 70) == ("GLONASS", 6)
    assert label("QZSS", 194) == "J02"
    assert label("GPS", 5) == "G05"
    assert label("SBAS", 137) == "S137"


def test_tracker_reads_satellites_and_fix():
    t = GnssTracker()
    # UBX のバイト列が前にくっついていても、改行が途中で切れていても読める
    stream = b"\xb5\x62\x02\x13" + GSV_GPS + GSV_QZSS + GSV_QZSS_NO_SNR + GSA_GPS + GGA
    t.feed(stream[:30], now=100.0)
    t.feed(stream[30:], now=100.0)
    snap = t.snapshot(now=101.0)
    ids = {s["id"]: s for s in snap["satellites"]}
    assert set(ids) == {"G01", "G02", "S137", "J02", "J03", "J07", "J04", "J08"}
    assert ids["J02"]["snr"] == 41 and ids["J02"]["elevation"] == 62
    assert ids["J04"]["snr"] is None  # 見えているが追尾していない
    assert ids["G01"]["used"] and not ids["J02"]["used"]
    fix = snap["fix"]
    assert fix["quality"] == 2 and fix["satellites_used"] == 12
    assert round(fix["latitude"], 4) == 35.6802 and round(fix["longitude"], 4) == 139.767
    assert fix["altitude_m"] == 10.0 and fix["time_utc"] == "03:15:00"


def test_old_satellites_are_dropped():
    t = GnssTracker()
    t.feed(GSV_QZSS + GGA, now=100.0)
    snap = t.snapshot(now=200.0)
    assert snap["satellites"] == [] and snap["fix"] is None


def test_writer_and_body(tmp_path):
    path = tmp_path / "gnss" / "status.json"
    w = StatusWriter(path)
    w.feed(GSV_QZSS + GGA)
    body = json.loads(path.read_text(encoding="utf-8"))
    assert len(body["satellites"]) == 3
    out = gnss_body(path)
    assert out["enabled"] and not out["stale"] and out["fix"]["quality"] == 2
    assert gnss_body(path, now=path.stat().st_mtime + 60)["stale"]
    assert gnss_body(tmp_path / "none.json") == {"enabled": False}
