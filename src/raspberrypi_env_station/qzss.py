"""みちびき災危通報。qzss_dcr が日ごとに書く JSONL（data/qzss_dcr/YYYYMMDD.jsonl）を読み、
表示板のお知らせに流す通報を選ぶ。

同じ通報は数秒〜数分おきに何度も届くので、message_id で 1 つにまとめる。
日本中の通報が届くので、拠点に関係するもの（本文に keywords のどれかを含むもの）だけを選ぶ。
海上警報は沖合の海域の話なので出さない。南海トラフ地震に関連する情報はどこでも出す。
"""

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

SKIP_TYPES = {"qzss.dcr.marine"}  # 海上警報
ALWAYS_TYPES = {"qzss.dcr.nankai_trough_earthquake"}  # 南海トラフ地震に関連する情報
MAX_NOTICES = 5
SUMMARY_CHARS = 140


@dataclass(frozen=True)
class QzssConfig:
    directory: Path = Path("data/qzss_dcr")
    # 拠点に関係する通報を選ぶ言葉（「東京」「石狩」など）。本文にどれかがあれば出す
    keywords: tuple[str, ...] = ()
    hours: float = 6  # 受信からこれだけのあいだお知らせに出す
    enabled: bool = False


def load_reports(directory: Path, now: datetime) -> list[dict[str, Any]]:
    """今日と昨日のファイルから通報を読み、message_id ごとに最後に受けたものを残す（古い順）。"""
    by_id: dict[str, dict[str, Any]] = {}
    for day in (now - timedelta(days=1), now):
        path = directory / f"{day:%Y%m%d}.jsonl"
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            continue
        except OSError as e:
            log.warning("%s を読めません: %s", path, e)
            continue
        for line in lines:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue  # 書きかけの行など
            if not isinstance(rec, dict) or "received" not in rec:
                continue
            key = str(rec.get("message_id") or line)
            by_id.pop(key, None)  # 受け直したら新しい方を後ろに
            by_id[key] = rec
    return sorted(by_id.values(), key=lambda r: r["received"])


def _text(rec: dict[str, Any]) -> str:
    texts = rec.get("texts") or {}
    return str(texts.get("ja") or (rec.get("app") or {}).get("text_ja") or "")


def is_relevant(rec: dict[str, Any], keywords: tuple[str, ...]) -> bool:
    kind = rec.get("type")
    if kind in SKIP_TYPES:
        return False
    if kind in ALWAYS_TYPES:
        return True
    text = _text(rec)
    return any(k in text for k in keywords)


def notice_of(rec: dict[str, Any]) -> dict[str, Any]:
    """お知らせに流す形：1 行目の見出しと、発表時刻を除いた本文を 1 行に詰めたもの。"""
    lines = [ln.strip() for ln in _text(rec).splitlines()]
    title = lines[0] if lines else "災危通報"
    body = [ln for ln in lines[1:] if ln and not ln.startswith("発表時刻")]
    summary = "　".join(body)
    if len(summary) > SUMMARY_CHARS:
        summary = summary[: SUMMARY_CHARS - 1] + "…"
    return {
        "received": datetime.fromtimestamp(rec["received"]).astimezone().isoformat(),
        "type": rec.get("type"),
        "title": title,
        "summary": summary,
    }


def qzss_body(config: QzssConfig, now: datetime | None = None) -> dict[str, Any]:
    """表示板に返す形。訓練の通報は数にも入れない。"""
    if not config.enabled:
        return {"enabled": False}
    now = now or datetime.now().astimezone()
    reports = [r for r in load_reports(config.directory, now) if not r.get("is_test")]
    day_ago = (now - timedelta(days=1)).timestamp()
    since = (now - timedelta(hours=config.hours)).timestamp()
    recent = [r for r in reports if r["received"] >= day_ago]
    shown = [
        r for r in reversed(recent) if r["received"] >= since and is_relevant(r, config.keywords)
    ]
    last = recent[-1]["received"] if recent else None
    return {
        "enabled": True,
        "last_received": datetime.fromtimestamp(last).astimezone().isoformat() if last else None,
        "count_24h": len(recent),
        "notices": [notice_of(r) for r in shown[:MAX_NOTICES]],
    }
