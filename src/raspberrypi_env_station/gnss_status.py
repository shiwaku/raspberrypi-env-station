"""GNSS の受信のようす（見えている衛星と位置）。

gnss-relay が受信機から読んだバイト列の中の NMEA（GSV・GSA・GGA）を読み解き、
数秒ごとに要約を JSON（既定 data/gnss/status.json）に書く。env-dashboard はそれを /api/gnss で返す。
中継するバイト列そのものは変えない（qzss_dcr の受信を邪魔しない）。

NMEA 4.11 の決まり:
- GSV：見えている衛星（番号・仰角・方位角・信号の強さ C/N0）。送り手（talker）で衛星の種類がわかる
- GSA：測位に使っている衛星の番号。最後の欄が衛星の種類
  （1 GPS・2 GLONASS・3 Galileo・4 BeiDou・5 QZSS・6 NavIC）
- GGA：位置・測位の状態・使っている衛星の数
"""

import json
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

DEFAULT_PATH = Path("data/gnss/status.json")
KEEP_S = 10.0  # これより長く GSV に出てこない衛星は外す
USED_KEEP_S = 3.0  # GSA の「使っている」を覚えておく時間
WRITE_EVERY_S = 5.0
STALE_S = 30.0  # 要約がこれより古ければ、受信機から届いていないとみなす

# 送り手 → 衛星の種類
TALKERS = {"GP": "GPS", "GL": "GLONASS", "GA": "Galileo", "GB": "BeiDou", "BD": "BeiDou",
           "GQ": "QZSS", "QZ": "QZSS", "GI": "NavIC"}  # fmt: skip
# GSA の最後の欄 → 衛星の種類
GSA_SYSTEMS = {1: "GPS", 2: "GLONASS", 3: "Galileo", 4: "BeiDou", 5: "QZSS", 6: "NavIC"}
# 衛星の番号の頭文字（RINEX の書き方）
LETTERS = {"GPS": "G", "SBAS": "S", "GLONASS": "R", "Galileo": "E", "BeiDou": "C",
           "QZSS": "J", "NavIC": "I"}  # fmt: skip
FIX_LABELS = {0: "測位できていない", 1: "単独測位", 2: "補強つき（SBAS など）",
              4: "RTK", 5: "RTK（float）", 6: "推測", 7: "手入力"}  # fmt: skip


def checksum_ok(line: str) -> bool:
    """$...*hh の hh が、$ と * のあいだの XOR と合うか。"""
    if not line.startswith("$") or "*" not in line:
        return False
    body, _, given = line[1:].partition("*")
    calc = 0
    for ch in body:
        calc ^= ord(ch)
    try:
        return calc == int(given[:2], 16)
    except ValueError:
        return False


def satellite_id(system: str, nmea_id: int) -> tuple[str, int]:
    """NMEA の衛星番号を、衛星の種類と本来の番号（PRN など）にする。

    GPS の送り手の 33〜64 は SBAS（PRN = 番号 + 87）。QZSS は 1〜10 が PRN 193〜202。
    """
    if system == "GPS" and 33 <= nmea_id <= 64:
        return "SBAS", nmea_id + 87
    if system == "GLONASS" and nmea_id > 64:
        return "GLONASS", nmea_id - 64
    if system == "QZSS" and nmea_id <= 10:
        return "QZSS", nmea_id + 192
    return system, nmea_id


def label(system: str, prn: int) -> str:
    """表示用の番号（G05・J02 など）。QZSS は 193 → J01。SBAS は PRN のまま（S137）。"""
    letter = LETTERS.get(system, "?")
    if system == "QZSS" and prn > 192:
        return f"{letter}{prn - 192:02d}"
    return f"{letter}{prn:02d}"


def _int(s: str) -> int | None:
    try:
        return int(s)
    except ValueError:
        return None


def _float(s: str) -> float | None:
    try:
        return float(s)
    except ValueError:
        return None


def _degrees(value: str, hemi: str) -> float | None:
    """ddmm.mmmm（経度は dddmm.mmmm）を十進の度にする。"""
    v = _float(value)
    if v is None:
        return None
    deg = int(v // 100)
    out = deg + (v - deg * 100) / 60
    return -out if hemi in ("S", "W") else out


@dataclass
class Satellite:
    system: str
    prn: int
    elevation: int | None
    azimuth: int | None
    snr: int | None  # C/N0（dB-Hz）。追尾していなければ None
    seen: float


@dataclass
class GnssTracker:
    """受信機のバイト列を少しずつ受け取り、衛星と位置を覚えておく。"""

    satellites: dict[tuple[str, int], Satellite] = field(default_factory=dict)
    used: dict[tuple[str, int], float] = field(default_factory=dict)
    fix: dict[str, Any] | None = None
    fix_seen: float = 0.0
    last_data: float = 0.0
    _buf: bytes = b""

    def feed(self, data: bytes, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        self._buf += data
        *lines, self._buf = self._buf.split(b"\n")
        if len(self._buf) > 4096:  # UBX などで改行が来ないまま溜まったら捨てる
            self._buf = b""
        for raw in lines:
            i = raw.rfind(b"$")  # 前に UBX のバイト列がくっついていることがある
            if i < 0:
                continue
            line = raw[i:].strip().decode("ascii", "replace")
            if checksum_ok(line):
                self.handle(line, now)

    def handle(self, line: str, now: float) -> None:
        fields = line[1:].split("*")[0].split(",")
        talker, kind = fields[0][:2], fields[0][2:]
        if kind == "GSV" and talker in TALKERS:
            self._gsv(TALKERS[talker], fields, now)
        elif kind == "GSA":
            self._gsa(fields, now)
        elif kind == "GGA":
            self._gga(fields, now)

    def _gsv(self, system: str, f: list[str], now: float) -> None:
        sats = f[4:]
        if len(sats) % 4 == 1:  # 最後の欄は信号の種類（NMEA 4.10 以降）
            sats = sats[:-1]
        for i in range(0, len(sats) - 3, 4):
            n = _int(sats[i])
            if n is None:
                continue
            kind, prn = satellite_id(system, n)
            key = (kind, prn)
            snr = _int(sats[i + 3])
            old = self.satellites.get(key)
            # 同じ衛星が信号ごとに何度か出てくる。強い方の値を残す（同じ周期のうち）
            if old and now - old.seen < 1.0 and (snr is None or (old.snr or 0) > snr):
                snr = old.snr
            self.satellites[key] = Satellite(
                kind, prn, _int(sats[i + 1]), _int(sats[i + 2]), snr, now
            )
        self.last_data = now

    def _gsa(self, f: list[str], now: float) -> None:
        if len(f) < 18:
            return
        system = GSA_SYSTEMS.get(_int(f[18]) or 0, "GPS") if len(f) > 18 else "GPS"
        for s in f[3:15]:
            n = _int(s)
            if n is not None:
                self.used[satellite_id(system, n)] = now

    def _gga(self, f: list[str], now: float) -> None:
        if len(f) < 10:
            return
        quality = _int(f[6]) or 0
        self.fix = {
            "time_utc": f[1][:2] + ":" + f[1][2:4] + ":" + f[1][4:6] if len(f[1]) >= 6 else None,
            "quality": quality,
            "label": FIX_LABELS.get(quality, f"状態 {quality}"),
            "latitude": _degrees(f[2], f[3]) if quality else None,
            "longitude": _degrees(f[4], f[5]) if quality else None,
            "altitude_m": _float(f[9]) if quality else None,
            "satellites_used": _int(f[7]),
            "hdop": _float(f[8]),
        }
        self.fix_seen = now
        self.last_data = now

    def snapshot(self, now: float | None = None) -> dict[str, Any]:
        now = time.monotonic() if now is None else now
        self.satellites = {k: s for k, s in self.satellites.items() if now - s.seen <= KEEP_S}
        self.used = {k: t for k, t in self.used.items() if now - t <= USED_KEEP_S}
        sats = sorted(self.satellites.values(), key=lambda s: (s.system, s.prn))
        return {
            "updated": datetime.now(UTC).astimezone().isoformat(timespec="seconds"),
            "fix": self.fix if self.fix and now - self.fix_seen <= KEEP_S else None,
            "satellites": [
                {
                    "system": s.system,
                    "id": label(s.system, s.prn),
                    "prn": s.prn,
                    "elevation": s.elevation,
                    "azimuth": s.azimuth,
                    "snr": s.snr,
                    "used": (s.system, s.prn) in self.used,
                }
                for s in sats
            ],
        }


class StatusWriter:
    """数秒ごとに要約をファイルへ書く（書きかけを読まれないよう、別名に書いてから置き換える）。"""

    def __init__(self, path: Path, tracker: GnssTracker | None = None) -> None:
        self.path = path
        self.tracker = tracker or GnssTracker()
        self.next_write = 0.0
        self.failed = False

    def feed(self, data: bytes) -> None:
        now = time.monotonic()
        self.tracker.feed(data, now)
        if now >= self.next_write and self.tracker.last_data:
            self.next_write = now + WRITE_EVERY_S
            self.write(self.tracker.snapshot(now))

    def write(self, body: dict[str, Any]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
            self.failed = False
        except OSError as e:
            if not self.failed:  # 書けないときも中継は止めない。記録は 1 回だけ
                log.warning("%s に書けません: %s", self.path, e)
                self.failed = True


def gnss_body(path: Path = DEFAULT_PATH, now: float | None = None) -> dict[str, Any]:
    """表示板に返す形。ファイルが無ければ enabled: false。古ければ stale: true。"""
    try:
        text = path.read_text(encoding="utf-8")
        mtime = path.stat().st_mtime
    except FileNotFoundError:
        return {"enabled": False}
    except OSError as e:
        log.warning("%s を読めません: %s", path, e)
        return {"enabled": False}
    try:
        body = json.loads(text)
    except json.JSONDecodeError:
        return {"enabled": True, "stale": True, "fix": None, "satellites": []}
    now = time.time() if now is None else now
    return {"enabled": True, "stale": now - mtime > STALE_S, **body}
