"""env-dashboard の計測値・天気・運行状況・飛行機を AI から読めるようにする MCP サーバー。

標準入出力で MCP（JSON-RPC）を話し、Pi の中で env-dashboard の API（127.0.0.1:8080）を読む。
Pi をネットワークに開かずに済むよう、AI 側の PC からは SSH 越しに起動する。

    ssh pi.local raspberrypi-env-station/.venv/bin/env-mcp

読むだけで、計測や設定を変える道具は持たない。
"""

import argparse
import json
import math
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from importlib.metadata import version
from typing import Any, TextIO

from raspberrypi_env_station.aircraft import AIRPORT_CENTERS
from raspberrypi_env_station.dashboard import MAX_HOURS, METRICS

DEFAULT_URL = "http://127.0.0.1:8080"
# 新しい順。クライアントが言った版を知っていればそれで、知らなければ先頭で答える
PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
TIMEOUT_S = 10
HISTORY_POINTS = 48  # 推移として返す点の上限。多すぎると AI の文脈を食う
AIRCRAFT_RADIUS_KM = 50  # 表示板の円と同じ
MAX_RADIUS_KM = 74  # env-dashboard が取っている範囲（40 海里）
VRATE_THRESHOLD = 300  # これ以上の昇降率（ft/分）を「上昇中」「降下中」と数える

INSTRUCTIONS = (
    "Raspberry Pi の環境ステーション（オフィスの CO2・温度・湿度）と、表示板に出している"
    "天気・運行状況・空港まわりの飛行機を読む。時刻は ISO 8601（UTC か +09:00 付き）か、"
    "UNIX 時刻のミリ秒（fetchedAt）。飛行機は ADS-B の受信データで、着陸・離陸は高度と"
    "昇降率からの推定になり、公式の情報ではない。"
)


class ApiError(Exception):
    pass


class Dashboard:
    """env-dashboard の /api を読む。"""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def get(self, path: str, **query: Any) -> Any:
        url = self.base_url + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        try:
            with urllib.request.urlopen(url, timeout=TIMEOUT_S) as res:
                return json.load(res)
        except urllib.error.HTTPError as e:
            try:
                message = json.load(e).get("error", str(e))
            except ValueError:
                message = str(e)
            raise ApiError(message) from e
        except (urllib.error.URLError, TimeoutError) as e:
            raise ApiError(f"env-dashboard（{self.base_url}）に届かない: {e}") from e


def distance_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0088 * 2 * math.asin(math.sqrt(a))


def thin(points: list[Any], max_points: int) -> list[Any]:
    """等間隔に間引く（最初と最後の点は必ず残す）。"""
    if len(points) <= max_points:
        return points
    step = (len(points) - 1) / (max_points - 1)
    return [points[round(i * step)] for i in range(max_points)]


def _number(args: dict[str, Any], key: str, default: float, upper: float) -> float:
    v = args.get(key, default)
    if not isinstance(v, int | float) or isinstance(v, bool) or not 0 < v <= upper:
        raise ValueError(f"{key} は 0 より大きく {upper} 以下の数")
    return v


# --- 道具 ---------------------------------------------------------------


def current_readings(api: Dashboard, args: dict[str, Any]) -> Any:
    return {"station": api.get("/api/config").get("station"), "latest": api.get("/api/latest")}


def reading_history(api: Dashboard, args: dict[str, Any]) -> Any:
    metric = args.get("metric")
    if metric not in METRICS:
        raise ValueError(f"metric は {', '.join(METRICS)} のどれか")
    hours = _number(args, "hours", 24, MAX_HOURS)
    points = api.get("/api/series", metric=metric, hours=hours)["points"]
    stats = None
    if points:
        lo = min(points, key=lambda p: p[1])
        hi = max(points, key=lambda p: p[1])
        stats = {
            "min": {"ts": lo[0], "value": lo[1]},
            "max": {"ts": hi[0], "value": hi[1]},
            "mean": round(sum(v for _, v in points) / len(points), 2),
            "first": {"ts": points[0][0], "value": points[0][1]},
            "last": {"ts": points[-1][0], "value": points[-1][1]},
        }
    return {
        "metric": metric,
        "hours": hours,
        "stats": stats,
        "points": thin(points, HISTORY_POINTS),
        "note": f"points は最大 {HISTORY_POINTS} 点に間引いた [時刻, 値] の並び",
    }


def weather(api: Dashboard, args: dict[str, Any]) -> Any:
    return api.get("/api/weather")


def transit(api: Dashboard, args: dict[str, Any]) -> Any:
    body = api.get("/api/transit")
    if not body.get("enabled"):
        return {"enabled": False, "note": "config.toml に [transit] の設定がない"}
    keep = ("enabled", "flights", "trains", "fetched_at", "error", "sources", "routes")
    return {k: body.get(k) for k in keep}


def aircraft(api: Dashboard, args: dict[str, Any]) -> Any:
    index = api.get("/api/aircraft")
    if not index.get("enabled"):
        return {"enabled": False, "note": "config.toml に [aircraft] の設定がない"}
    code = str(args.get("airport") or index["airports"][0]).upper()
    if code not in index["airports"]:
        raise ValueError(f"airport は {', '.join(index['airports'])} のどれか")
    radius = _number(args, "radius_km", AIRCRAFT_RADIUS_KM, MAX_RADIUS_KM)
    body = api.get(f"/api/aircraft/{code}")
    clon, clat = AIRPORT_CENTERS[code]
    rows = []
    for ac in body["aircraft"]:
        d = round(distance_km(clon, clat, ac["lon"], ac["lat"]), 1)
        if d <= radius:
            rows.append({**ac, "distanceKm": d})
    rows.sort(key=lambda r: r["distanceKm"])
    airborne = [r for r in rows if not r["onGround"]]
    # 地上の機体（駐機中を含む）は数が多く AI の文脈を食うので、頼まれたときだけ並べる
    include_ground = args.get("include_ground") is True
    return {
        "airport": code,
        "radiusKm": radius,
        "source": body["source"],
        "fetchedAt": body["fetchedAt"],
        "error": body["error"],
        "counts": {
            "total": len(rows),
            "onGround": len(rows) - len(airborne),
            "descending": sum(1 for r in airborne if (r["vrate"] or 0) <= -VRATE_THRESHOLD),
            "climbing": sum(1 for r in airborne if (r["vrate"] or 0) >= VRATE_THRESHOLD),
        },
        "aircraft": rows if include_ground else airborne,
        "units": "alt は気圧高度 ft、gs は対地速度 kt、vrate は ft/分、track は真方位の度",
        "attribution": "ADS-B 受信データ（adsb.lol は ODbL、adsb.fi は非商用のみ）",
    }


def qzss(api: Dashboard, args: dict[str, Any]) -> Any:
    body = api.get("/api/qzss")
    if not body.get("enabled"):
        return {"enabled": False, "note": "config.toml に [qzss] の設定がない"}
    return {
        **body,
        "note": "notices は表示板に出している通報（訓練を除く、新しい順）。"
        "count_24h は直近 24 時間に受けた通報の数",
    }


def gnss(api: Dashboard, args: dict[str, Any]) -> Any:
    body = api.get("/api/gnss")
    if not body.get("enabled"):
        return {"enabled": False, "note": "gnss-relay が受信のようすを書いていない"}
    sats = body.get("satellites") or []
    systems: dict[str, dict[str, Any]] = {}
    for s in sats:
        row = systems.setdefault(s["system"], {"tracked": 0, "used": 0, "ids": []})
        if s.get("snr") is not None:
            row["tracked"] += 1
        if s.get("used"):
            row["used"] += 1
        row["ids"].append(s["id"])
    out: dict[str, Any] = {
        "updated": body.get("updated"),
        "stale": body.get("stale"),
        "fix": body.get("fix"),
        "counts": {
            "visible": len(sats),
            "tracked": sum(r["tracked"] for r in systems.values()),
            "used": sum(r["used"] for r in systems.values()),
        },
        "systems": systems,
        "note": "visible は空にあるはずの衛星、tracked は信号を受けている衛星、"
        "used は位置を求めるのに使っている衛星。ids の J はみちびき（QZSS）、"
        "G は GPS、E は Galileo、C は BeiDou、R は GLONASS、S は SBAS",
    }
    if args.get("include_satellites") is True:
        out["satellites"] = sats
    return out


def _schema(properties: dict[str, Any] | None = None, required: list[str] | None = None) -> Any:
    s: dict[str, Any] = {"type": "object", "properties": properties or {}}
    if required:
        s["required"] = required
    return s


Tool = Callable[[Dashboard, dict[str, Any]], Any]
TOOLS: dict[str, tuple[Tool, str, dict[str, Any]]] = {
    "current_readings": (
        current_readings,
        "オフィスの CO2（ppm）・温度（℃）・湿度（%）の最新値と、設置場所",
        _schema(),
    ),
    "reading_history": (
        reading_history,
        "CO2・温度・湿度のどれか 1 つの、直近の推移と最小・最大・平均",
        _schema(
            {
                "metric": {"type": "string", "enum": list(METRICS)},
                "hours": {
                    "type": "number",
                    "description": f"何時間さかのぼるか（既定 24、最大 {MAX_HOURS}）",
                },
            },
            ["metric"],
        ),
    ),
    "weather": (
        weather,
        "拠点ごとの天気予報（天気・降水確率・最高/最低気温）と警報・注意報（気象庁）",
        _schema(),
    ),
    "transit": (
        transit,
        "設定した航空便と鉄道の運行状況（公共交通オープンデータ）",
        _schema(),
    ),
    "aircraft": (
        aircraft,
        "空港のまわりを飛んでいる機体（ADS-B）。空港から近い順に、便名・機体記号・機種・"
        "高度・速度・昇降率・距離。降下中で低い機体は着陸に、上昇中は離陸後とみてよい",
        _schema(
            {
                "airport": {
                    "type": "string",
                    "description": "空港コード（HND=羽田、CTS=新千歳）。省略すると最初の空港",
                },
                "radius_km": {
                    "type": "number",
                    "description": f"空港から何 km まで（既定 {AIRCRAFT_RADIUS_KM}、"
                    f"最大 {MAX_RADIUS_KM}）",
                },
                "include_ground": {
                    "type": "boolean",
                    "description": "地上の機体も並べるか（既定 false。数は counts.onGround）",
                },
            }
        ),
    ),
    "qzss": (
        qzss,
        "みちびき（QZSS）の災危通報（災害・危機管理通報）。最後に受けた時刻、"
        "24 時間の件数、表示板に出している通報（地震・津波・気象など）",
        _schema(),
    ),
    "gnss": (
        gnss,
        "GNSS 受信機の受信のようす。衛星の種類（GPS・みちびき・Galileo・BeiDou など）"
        "ごとの数と番号、測位の状態、位置（緯度・経度・高さ）",
        _schema(
            {
                "include_satellites": {
                    "type": "boolean",
                    "description": "衛星ごとの仰角・方位角・信号の強さも並べるか（既定 false）",
                },
            }
        ),
    ),
}

READ_ONLY = {"readOnlyHint": True, "openWorldHint": False}


# --- MCP（JSON-RPC 2.0、1 行 1 メッセージ）---------------------------------


class Server:
    def __init__(self, api: Dashboard) -> None:
        self.api = api

    def handle(self, msg: Any) -> dict[str, Any] | None:
        """1 通に答える。通知（id なし）には何も返さない。"""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
            return error(
                msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid Request"
            )
        if "id" not in msg:
            return None
        id_, method = msg["id"], msg["method"]
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        match method:
            case "initialize":
                asked = params.get("protocolVersion")
                return result(
                    id_,
                    {
                        "protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
                        "capabilities": {"tools": {}},
                        "serverInfo": {
                            "name": "env-station",
                            "version": version("raspberrypi-env-station"),
                        },
                        "instructions": INSTRUCTIONS,
                    },
                )
            case "ping":
                return result(id_, {})
            case "tools/list":
                tools = [
                    {
                        "name": name,
                        "description": desc,
                        "inputSchema": schema,
                        "annotations": READ_ONLY,
                    }
                    for name, (_, desc, schema) in TOOLS.items()
                ]
                return result(id_, {"tools": tools})
            case "tools/call":
                args = params.get("arguments")
                return result(
                    id_, self.call(params.get("name"), args if isinstance(args, dict) else {})
                )
            case _:
                return error(id_, -32601, f"Method not found: {method}")

    def call(self, name: Any, args: dict[str, Any]) -> dict[str, Any]:
        if name not in TOOLS:
            return text_result(f"知らない道具: {name}", is_error=True)
        try:
            body = TOOLS[name][0](self.api, args)
        except (ApiError, ValueError) as e:
            return text_result(str(e), is_error=True)
        return text_result(json.dumps(body, ensure_ascii=False))


def result(id_: Any, value: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "result": value}


def error(id_: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def text_result(text: str, is_error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def serve(server: Server, stdin: TextIO, stdout: TextIO) -> None:
    for line in stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            reply: dict[str, Any] | None = error(None, -32700, "Parse error")
        else:
            reply = server.handle(msg)
        if reply is not None:
            try:
                stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
                stdout.flush()
            except OSError:
                return  # 相手（SSH やクライアント）が先に閉じた


def main() -> None:
    parser = argparse.ArgumentParser(description="env-dashboard を AI から読む MCP サーバー")
    parser.add_argument(
        "--url", default=DEFAULT_URL, help=f"env-dashboard の URL（既定 {DEFAULT_URL}）"
    )
    args = parser.parse_args()
    # 標準出力は MCP のやりとりだけに使う。日本語を確実に UTF-8 で出す
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    serve(Server(Dashboard(args.url)), sys.stdin, sys.stdout)


if __name__ == "__main__":
    main()
