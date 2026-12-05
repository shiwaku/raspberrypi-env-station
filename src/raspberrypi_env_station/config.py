"""TOML 設定ファイルの読み込み。"""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from raspberrypi_env_station.aircraft import AIRPORT_CENTERS, SOURCES, AircraftConfig
from raspberrypi_env_station.qzss import QzssConfig
from raspberrypi_env_station.transit import TransitConfig
from raspberrypi_env_station.weather import WeatherArea


@dataclass(frozen=True)
class SensorConfig:
    type: str  # "scd4x"
    options: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Station:
    """設置場所。固定設置なので GPS ではなく設定ファイルに書く（WGS84）。"""

    name: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class Office:
    """ダッシュボードの地図に並べる拠点（札幌・東京など）。WGS84。"""

    name: str
    latitude: float
    longitude: float
    label: str = ""  # 地図の札に添える英字（SAPPORO など）
    title: str = ""  # 地図の札と吹き出しに出す正式な名前（札幌本社 など）。空なら name
    address: str = ""  # 印を押したときに出す住所
    # MapLibre のズーム。512px のタイルが基準なので、地理院タイル（256px）のズームより 1 小さい
    zoom: float = 12
    weather: WeatherArea | None = None  # 天気予報と警報・注意報（気象庁）


@dataclass(frozen=True)
class Camera:
    """表示板の「カメラ」のページに出す YouTube のライブ配信。"""

    name: str  # 見出し（東京 など）
    title: str  # 何が映っているか（御茶ノ水 神田駿河台 など）
    # 配信の動画 ID と、配信しているチャンネルの ID（UC…）。少なくともどちらか 1 つ。
    # 配信をやり直すと動画 ID は変わるので、チャンネル ID も書いておくと、
    # env-dashboard がそのチャンネルのいまの配信を探して切り替える
    youtube_video: str = ""
    youtube_channel: str = ""
    credit: str = ""  # 配信者・権利者の表示
    # チャンネルのいまの配信に切り替えるとき、題名に含まれているはずの言葉。無ければ title を使う
    # （ニュースのチャンネルは同時にいくつも配信するので、違う配信に切り替えないため）
    match: str = ""
    # カメラのおおよその位置（WGS84）。書けば拠点の地図にカメラの印を出す
    latitude: float | None = None
    longitude: float | None = None


MAX_CAMERA_PLACES = 2  # カメラの枠（name ごと）の数
MAX_CAMERAS_PER_PLACE = 6  # 1 つの枠で切り替えられるカメラの数
_YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]+$")


@dataclass(frozen=True)
class DashboardConfig:
    """大型モニター用ダッシュボードの設定。"""

    host: str = "127.0.0.1"  # 共用 Wi-Fi から開けないよう Pi 自身だけで待ち受ける
    port: int = 8080
    offices: tuple[Office, ...] = ()  # 空なら設置場所（station）を 1 つだけ出す
    cameras: tuple[Camera, ...] = ()  # 空なら「カメラ」のページを出さない


@dataclass(frozen=True)
class Config:
    database: Path
    interval_s: float
    sensors: list[SensorConfig]
    station: Station | None = None
    dashboard: DashboardConfig = field(default_factory=DashboardConfig)
    transit: TransitConfig = field(default_factory=TransitConfig)
    aircraft: AircraftConfig = field(default_factory=AircraftConfig)
    qzss: QzssConfig = field(default_factory=QzssConfig)


_KNOWN_TYPES = {"scd4x"}


def parse_station(data: dict[str, Any] | None) -> Station | None:
    if not data:
        return None
    lat, lon = float(data["latitude"]), float(data["longitude"])
    _check_lat_lon(lat, lon)
    return Station(name=str(data.get("name", "")), latitude=lat, longitude=lon)


def _check_lat_lon(lat: float, lon: float) -> None:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError(f"緯度経度が範囲外です: {lat}, {lon}")


def parse_office(data: dict[str, Any]) -> Office:
    lat, lon = float(data["latitude"]), float(data["longitude"])
    _check_lat_lon(lat, lon)
    zoom = float(data.get("zoom", 12))
    if not 0 <= zoom <= 18:
        raise ValueError(f"zoom は 0〜18 にしてください: {zoom}")
    return Office(
        name=str(data["name"]),
        latitude=lat,
        longitude=lon,
        label=str(data.get("label", "")),
        title=str(data.get("title", "")),
        address=str(data.get("address", "")),
        zoom=zoom,
        weather=parse_weather_area(data.get("weather")),
    )


_CODE_LENGTHS = {"office": 6, "area": 6, "station": 5, "city": 7}


def parse_weather_area(data: dict[str, Any] | None) -> WeatherArea | None:
    if not data:
        return None
    codes = {k: str(data.get(k, "")) for k in _CODE_LENGTHS}
    if bad := [k for k, n in _CODE_LENGTHS.items() if not re.fullmatch(rf"\d{{{n}}}", codes[k])]:
        raise ValueError(f"weather の {bad} は気象庁のコード（数字）にしてください: {codes}")
    return WeatherArea(**codes)


MAX_OFFICES = 2  # 画面の上半分に並べられる数


def parse_camera(data: dict[str, Any]) -> Camera:
    video = str(data.get("youtube_video", ""))
    channel = str(data.get("youtube_channel", ""))
    if not video and not channel:
        raise ValueError("dashboard.cameras には youtube_video か youtube_channel を書いてください")
    for v in (video, channel):
        if v and not _YOUTUBE_ID.match(v):
            raise ValueError(f"YouTube の ID が正しくありません: {v!r}")
    if channel and not channel.startswith("UC"):
        raise ValueError(f"youtube_channel は UC で始まるチャンネル ID にしてください: {channel!r}")
    lat, lon = data.get("latitude"), data.get("longitude")
    if (lat is None) != (lon is None):
        raise ValueError("dashboard.cameras の latitude・longitude は両方書くか、両方書かない")
    if lat is not None and lon is not None:
        lat, lon = float(lat), float(lon)
        _check_lat_lon(lat, lon)
    return Camera(
        name=str(data["name"]),
        title=str(data.get("title", "")),
        youtube_video=video,
        youtube_channel=channel,
        credit=str(data.get("credit", "")),
        match=str(data.get("match", "")),
        latitude=lat,
        longitude=lon,
    )


def parse_dashboard(data: dict[str, Any] | None) -> DashboardConfig:
    if not data:
        return DashboardConfig()
    offices = tuple(parse_office(o) for o in data.get("offices", []))
    if len(offices) > MAX_OFFICES:
        raise ValueError(f"dashboard.offices は {MAX_OFFICES} つまでにしてください")
    cameras = tuple(parse_camera(c) for c in data.get("cameras", []))
    places = [c.name for c in cameras]
    if len(set(places)) > MAX_CAMERA_PLACES:
        raise ValueError(f"dashboard.cameras の name は {MAX_CAMERA_PLACES} 種類までにしてください")
    if any(places.count(n) > MAX_CAMERAS_PER_PLACE for n in places):
        raise ValueError(
            f"dashboard.cameras は name ごとに {MAX_CAMERAS_PER_PLACE} つまでにしてください"
        )
    ids = [c.youtube_video or c.youtube_channel for c in cameras]
    if len(set(ids)) != len(ids):
        raise ValueError("dashboard.cameras に同じ配信が 2 回書かれています")
    return DashboardConfig(
        host=str(data.get("host", "127.0.0.1")),
        port=int(data.get("port", 8080)),
        offices=offices,
        cameras=cameras,
    )


AIRLINES = ("JAL", "ANA")  # ODPT で運航情報が取れる航空会社


def parse_transit(data: dict[str, Any] | None) -> TransitConfig:
    if not data:
        return TransitConfig()
    routes = []
    for route in data.get("flight_routes", []):
        if len(route) != 2 or not all(isinstance(c, str) and len(c) == 3 for c in route):
            raise ValueError(f"flight_routes は [出発, 到着] の空港コード（3 文字）: {route}")
        routes.append((route[0].upper(), route[1].upper()))
    airlines = tuple(data.get("airlines", AIRLINES))
    if unknown := [a for a in airlines if a not in AIRLINES]:
        raise ValueError(f"未対応の航空会社: {unknown}（{list(AIRLINES)} から選ぶ）")
    railways = tuple(data.get("railways", []))
    if bad := [r for r in railways if not str(r).startswith("odpt.Railway:")]:
        raise ValueError(f"railways は odpt.Railway: で始まる ID にしてください: {bad}")
    focus = tuple(data.get("focus_railways", []))
    if bad := [r for r in focus if not str(r).startswith("odpt.Railway:")]:
        raise ValueError(f"focus_railways は odpt.Railway: で始まる ID にしてください: {bad}")
    interval = float(data.get("interval_s", 300))
    if interval < 60:
        raise ValueError("transit.interval_s は 60 秒以上にしてください（ODPT に負荷をかけない）")
    return TransitConfig(
        odpt_token=str(data.get("odpt_token", "")),
        interval_s=interval,
        flight_routes=tuple(routes),
        airlines=airlines,
        railways=railways,
        focus_railways=focus,
        focus_label=str(data.get("focus_label", "")),
        contact=str(data.get("contact", "")),
    )


MIN_AIRCRAFT_INTERVAL_S = 10  # adsb.fi は 1 秒 1 回まで。空港が増えても間に合うよう余裕をみる


def parse_aircraft(data: dict[str, Any] | None) -> AircraftConfig:
    if not data:
        return AircraftConfig()
    airports = tuple(str(c).upper() for c in data.get("airports", []))
    if unknown := [c for c in airports if c not in AIRPORT_CENTERS]:
        raise ValueError(f"未対応の空港: {unknown}（{list(AIRPORT_CENTERS)} から選ぶ）")
    if len(set(airports)) != len(airports):
        raise ValueError(f"aircraft.airports に同じ空港が 2 回あります: {list(airports)}")
    if len(airports) > MAX_OFFICES:
        raise ValueError(f"aircraft.airports は {MAX_OFFICES} つまでにしてください")
    primary = str(data.get("primary", "adsb.lol"))
    if primary not in SOURCES:
        raise ValueError(f"aircraft.primary は {list(SOURCES)} のどちらか: {primary}")
    interval = float(data.get("interval_s", 30))
    if interval < MIN_AIRCRAFT_INTERVAL_S:
        raise ValueError(f"aircraft.interval_s は {MIN_AIRCRAFT_INTERVAL_S} 秒以上にしてください")
    return AircraftConfig(airports=airports, primary=primary, interval_s=interval)  # type: ignore[arg-type]


def parse_qzss(data: dict[str, Any] | None) -> QzssConfig:
    """[qzss]（みちびき災危通報）。書かなければ表示板に出さない。"""
    if data is None:
        return QzssConfig()
    keywords = tuple(str(k) for k in data.get("keywords", []))
    if not keywords:
        raise ValueError(
            'qzss.keywords に、拠点に関係する通報を選ぶ言葉（"東京" など）を書いてください'
        )
    hours = float(data.get("hours", 6))
    if hours <= 0:
        raise ValueError("qzss.hours は正の数にしてください")
    return QzssConfig(
        directory=Path(data.get("directory", "data/qzss_dcr")),
        keywords=keywords,
        hours=hours,
        enabled=True,
    )


def parse_config(data: dict[str, Any]) -> Config:
    interval = float(data.get("interval_s", 60))
    if interval <= 0:
        raise ValueError("interval_s は正の数にしてください")
    sensors = []
    for entry in data.get("sensors", []):
        entry = dict(entry)
        sensor_type = entry.pop("type", None)
        if sensor_type not in _KNOWN_TYPES:
            raise ValueError(f"未対応のセンサー種別: {sensor_type!r}（{sorted(_KNOWN_TYPES)}）")
        if entry.pop("enabled", True):
            sensors.append(SensorConfig(type=sensor_type, options=entry))
    return Config(
        database=Path(data.get("database", "data/readings.sqlite")),
        interval_s=interval,
        sensors=sensors,
        station=parse_station(data.get("station")),
        dashboard=parse_dashboard(data.get("dashboard")),
        transit=parse_transit(data.get("transit")),
        aircraft=parse_aircraft(data.get("aircraft")),
        qzss=parse_qzss(data.get("qzss")),
    )


def load_config(path: str | Path) -> Config:
    with open(path, "rb") as f:
        return parse_config(tomllib.load(f))
