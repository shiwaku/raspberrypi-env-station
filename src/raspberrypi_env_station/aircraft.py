"""空港のまわりを飛ぶ飛行機の位置を、ADS-B の受信データから取る。

adsb.lol と adsb.fi はどちらも ADSBExchange v2 互換の API で、受信局の数は adsb.lol の方が多い
（新千歳のまわりで差が出る）。

- adsb.lol: 1 日 500 回まで（応答の x-ratelimit-* で残りがわかる）。データは ODbL
- adsb.fi: 1 秒 1 回まで。日の上限はない。非商用の利用に限る

既定は adsb.lol で、残りが少なくなったら（または断られたら）上限が戻るまで adsb.fi に切り替える。
取得は env-dashboard の中で interval_s ごとに空港ごと 1 回だけ行い、画面からの問い合わせでは
手元の値を返す。画面（web/src/lib/aircraft.ts）が japan-airport-live と同じ形で読めるよう、
返す値のキーは japan-airport-live の API に合わせる（fetchedAt・onGround など）。
"""

import json
import logging
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Literal

log = logging.getLogger("raspberrypi_env_station.aircraft")

Source = Literal["adsb.lol", "adsb.fi"]
SOURCES: tuple[Source, ...] = ("adsb.lol", "adsb.fi")

# 空港の基準点（経度, 緯度）。web/src/lib/airports.ts と同じ値にする
AIRPORT_CENTERS: dict[str, tuple[float, float]] = {
    "HND": (139.7798, 35.5494),
    "CTS": (141.6923, 42.7752),
}

RADIUS_NM = 40  # 空港から半径何海里を取るか（約 74km）
LOL_RESERVE = 20  # adsb.lol の残りがこの回数以下になったら adsb.fi に切り替える
FI_MIN_GAP_S = 1.1  # adsb.fi は 1 秒 1 回まで
TIMEOUT_S = 20
USER_AGENT = "raspberrypi-env-station"


@dataclass(frozen=True)
class AircraftConfig:
    airports: tuple[str, ...] = ()  # AIRPORT_CENTERS のコード
    primary: Source = "adsb.lol"
    # 空港ごとに何秒おきに取るか。2 空港を 30 秒おきだと 1 日 5,760 回になり、
    # adsb.lol の 500 回は約 2 時間で尽きて、残りは adsb.fi から取る
    interval_s: float = 30

    @property
    def enabled(self) -> bool:
        return bool(self.airports)


def _num(v: Any) -> float | None:
    # bool は int の仲間なので除く
    return v if isinstance(v, int | float) and not isinstance(v, bool) else None


def _str(v: Any) -> str | None:
    return v.strip() if isinstance(v, str) and v.strip() else None


def normalize(raw: dict[str, Any]) -> dict[str, Any] | None:
    """adsb.lol・adsb.fi の 1 機分を画面に出す形にする。位置か機体の番号がなければ None。"""
    lon, lat, hex_ = _num(raw.get("lon")), _num(raw.get("lat")), _str(raw.get("hex"))
    if lon is None or lat is None or hex_ is None:
        return None
    on_ground = raw.get("alt_baro") == "ground"
    track = _num(raw.get("track"))
    vrate = _num(raw.get("baro_rate"))
    return {
        "hex": hex_,
        "flight": _str(raw.get("flight")),  # 便名（コールサイン）
        "reg": _str(raw.get("r")),  # 機体記号
        "type": _str(raw.get("t")),  # 機種（ICAO の型式コード）
        "lon": lon,
        "lat": lat,
        "alt": None if on_ground else _num(raw.get("alt_baro")),  # 気圧高度（ft）
        "onGround": on_ground,
        "gs": _num(raw.get("gs")),  # 対地速度（kt）
        "track": track if track is not None else _num(raw.get("true_heading")),
        "vrate": vrate if vrate is not None else _num(raw.get("geom_rate")),  # ft/分
        "squawk": _str(raw.get("squawk")),
        "seenPos": _num(raw.get("seen_pos")),  # 最後に位置を受信してからの秒数
    }


def _first_int(value: str | None) -> int | None:
    """'500, 500;w=86400' のような値から最初の数を取る。"""
    if not value:
        return None
    head = value.split(",", 1)[0].split(";", 1)[0].strip()
    return int(head) if head.isdigit() else None


@dataclass(frozen=True)
class Quota:
    remaining: int
    limit: int
    reset_at: float  # time.time()


@dataclass(frozen=True)
class FetchResult:
    source: Source
    now_ms: int  # データの時刻（UNIX ミリ秒）
    aircraft: list[dict[str, Any]]


class AdsbClient:
    """adsb.lol と adsb.fi を、上限を見ながら使い分ける。"""

    def __init__(self, primary: Source = "adsb.lol") -> None:
        self.primary = primary
        self.quota: Quota | None = None  # adsb.lol の残り
        self._fi_last = 0.0

    def _get(self, url: str) -> tuple[int, dict[str, str], Any]:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as res:
                return res.status, dict(res.headers), json.load(res)
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers or {}), None

    def lol_available(self, now: float | None = None) -> bool:
        q = self.quota
        if q is None or (now or time.time()) >= q.reset_at:
            return True
        return q.remaining > LOL_RESERVE

    def fetch_lol(self, lon: float, lat: float) -> FetchResult:
        status, headers, body = self._get(f"https://api.adsb.lol/v2/point/{lat}/{lon}/{RADIUS_NM}")
        h = {k.lower(): v for k, v in headers.items()}
        remaining = _first_int(h.get("x-ratelimit-remaining"))
        limit = _first_int(h.get("x-ratelimit-limit"))
        reset = _first_int(h.get("x-ratelimit-reset"))  # 戻るまでの秒数
        if status == 429:
            self.quota = Quota(0, limit or 0, time.time() + (reset or 3600))
        elif remaining is not None and limit is not None and reset is not None:
            self.quota = Quota(remaining, limit, time.time() + reset)
        if status != 200 or body is None:
            raise RuntimeError(f"adsb.lol: HTTP {status}")
        return FetchResult(
            "adsb.lol",
            int(body.get("now") or time.time() * 1000),
            [a for a in map(normalize, body.get("ac") or []) if a is not None],
        )

    def fetch_fi(self, lon: float, lat: float) -> FetchResult:
        wait = self._fi_last + FI_MIN_GAP_S - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._fi_last = time.monotonic()
        status, _, body = self._get(
            f"https://opendata.adsb.fi/api/v2/lat/{lat}/lon/{lon}/dist/{RADIUS_NM}"
        )
        if status != 200 or body is None:
            raise RuntimeError(f"adsb.fi: HTTP {status}")
        now = body.get("now")
        # adsb.fi の now は秒のことがある
        now_ms = int(now * 1000 if now and now < 1e12 else now or time.time() * 1000)
        return FetchResult(
            "adsb.fi",
            now_ms,
            [a for a in map(normalize, body.get("aircraft") or []) if a is not None],
        )

    def fetch(self, lon: float, lat: float) -> FetchResult:
        """先に使う取得元から順に試す。adsb.lol の残りが少なければ飛ばす。"""
        use_lol_first = self.primary == "adsb.lol" and self.lol_available()
        order: tuple[Source, ...] = (
            ("adsb.lol", "adsb.fi") if use_lol_first else ("adsb.fi", "adsb.lol")
        )
        errors = []
        for source in order:
            if source == "adsb.lol" and not self.lol_available():
                continue
            try:
                if source == "adsb.lol":
                    return self.fetch_lol(lon, lat)
                return self.fetch_fi(lon, lat)
            except (RuntimeError, OSError, ValueError) as e:
                errors.append(str(e))
        raise RuntimeError(" / ".join(errors) or "ADS-B を取得できませんでした")


@dataclass
class AirportSnapshot:
    source: Source | None = None
    now_ms: int | None = None
    aircraft: list[dict[str, Any]] = field(default_factory=list)
    fetched_at: float | None = None  # time.time()
    error: str | None = None


class AircraftCache:
    """interval_s ごとに各空港の機体を取り直して、最新の値を持っておく。"""

    def __init__(self, config: AircraftConfig, client: AdsbClient | None = None) -> None:
        self.config = config
        self.client = client or AdsbClient(config.primary)
        self._lock = threading.Lock()
        self._snapshots = {code: AirportSnapshot() for code in config.airports}
        self._stop = threading.Event()

    def snapshot(self, code: str) -> AirportSnapshot | None:
        with self._lock:
            return self._snapshots.get(code)

    def refresh(self) -> None:
        for code in self.config.airports:
            lon, lat = AIRPORT_CENTERS[code]
            try:
                r = self.client.fetch(lon, lat)
                snap = AirportSnapshot(r.source, r.now_ms, r.aircraft, time.time(), None)
            except Exception as e:  # 取れなかったときは前の値を残し、エラーだけ記録する
                log.warning("%s の機体を取れませんでした: %s", code, e)
                old = self.snapshot(code) or AirportSnapshot()
                snap = AirportSnapshot(old.source, old.now_ms, old.aircraft, old.fetched_at, str(e))
            with self._lock:
                self._snapshots[code] = snap

    def body(self, code: str) -> dict[str, Any] | None:
        """/api/aircraft/{code} の中身。japan-airport-live の AircraftResponse と同じ形。"""
        snap = self.snapshot(code)
        if snap is None:
            return None
        q = self.client.quota
        return {
            "airport": code,
            "source": snap.source,
            "now": snap.now_ms,
            "fetchedAt": int(snap.fetched_at * 1000) if snap.fetched_at else None,
            "quota": (
                {"remaining": q.remaining, "limit": q.limit, "resetAt": int(q.reset_at * 1000)}
                if q
                else None
            ),
            "aircraft": snap.aircraft,
            "error": snap.error,
        }

    def start(self) -> None:
        def loop() -> None:
            while not self._stop.is_set():
                self.refresh()
                self._stop.wait(self.config.interval_s)

        threading.Thread(target=loop, name="aircraft", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
