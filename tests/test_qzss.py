import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from raspberrypi_env_station.config import parse_qzss
from raspberrypi_env_station.qzss import QzssConfig, qzss_body

NOW = datetime(2026, 12, 5, 21, 0).astimezone()


def rec(minutes_ago: float, kind: str, text: str, msg: str, is_test: bool = False) -> dict:
    return {
        "received": (NOW - timedelta(minutes=minutes_ago)).timestamp(),
        "type": kind,
        "is_test": is_test,
        "message_id": msg,
        "texts": {"ja": text},
    }


def write(directory: Path, day: datetime, records: list[dict]) -> None:
    path = directory / f"{day:%Y%m%d}.jsonl"
    with path.open("a", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def config(tmp_path: Path) -> QzssConfig:
    return QzssConfig(directory=tmp_path, keywords=("東京", "石狩"), hours=6, enabled=True)


def test_picks_relevant_reports_and_dedupes(tmp_path):
    quake = "震度情報(発表)\n地震がありました。\n\n発表時刻: 12月5日20時40分\n\n東京都23区　震度3"
    write(
        tmp_path,
        NOW,
        [
            rec(60, "qzss.dcr.marine", "防災気象情報(海上)\n海上強風警報\n関東海域 東京湾", "m1"),
            rec(20, "qzss.dcr.seismic_intensity", quake, "q1"),
            rec(10, "qzss.dcr.seismic_intensity", quake, "q1"),  # 同じ通報を受け直した
            rec(5, "qzss.dcr.weather", "気象警報\n大雨警報\n福岡県", "w1"),  # 関係しない地域
            rec(3, "qzss.dcr.seismic_intensity", quake, "t1", is_test=True),  # 訓練
        ],
    )
    # 昨日のファイルの、6 時間より前の通報は数には入るが出さない
    write(
        tmp_path,
        NOW - timedelta(days=1),
        [rec(600, "qzss.dcr.weather", "気象警報\n石狩地方", "old")],
    )
    body = qzss_body(config(tmp_path), NOW)
    assert body["enabled"] is True
    assert body["count_24h"] == 4  # m1・q1・w1・old（訓練は数えない）
    assert body["last_received"].startswith("2026-12-05T20:55")
    assert [n["title"] for n in body["notices"]] == ["震度情報(発表)"]
    assert body["notices"][0]["summary"] == "地震がありました。　東京都23区　震度3"


def test_nankai_trough_is_always_shown(tmp_path):
    write(
        tmp_path,
        NOW,
        [rec(1, "qzss.dcr.nankai_trough_earthquake", "南海トラフ地震臨時情報\n調査中", "n1")],
    )
    assert len(qzss_body(config(tmp_path), NOW)["notices"]) == 1


def test_no_files_and_disabled(tmp_path):
    body = qzss_body(config(tmp_path), NOW)
    assert body == {"enabled": True, "last_received": None, "count_24h": 0, "notices": []}
    assert qzss_body(QzssConfig(), NOW) == {"enabled": False}


def test_broken_lines_are_skipped(tmp_path):
    (tmp_path / f"{NOW:%Y%m%d}.jsonl").write_text('{"received": \n', encoding="utf-8")
    assert qzss_body(config(tmp_path), NOW)["count_24h"] == 0


def test_parse_qzss():
    assert parse_qzss(None).enabled is False
    cfg = parse_qzss({"keywords": ["東京"], "hours": 3})
    assert cfg.enabled and cfg.keywords == ("東京",) and cfg.hours == 3
    with pytest.raises(ValueError):
        parse_qzss({})
