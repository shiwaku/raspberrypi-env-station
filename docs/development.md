# データと開発

## データ

`data/readings.sqlite` に保存する。時刻は UTC。

`readings` テーブル（1 行 = 1 時刻 × 1 センサー × 1 指標）:

| ts | sensor | metric | value |
|---|---|---|---|
| 2026-11-07T10:00:00+00:00 | scd4x | co2_ppm | 612 |
| 2026-11-07T10:00:00+00:00 | scd4x | temperature_c | 22.4 |

`station` テーブル（1 行だけ）: 起動時に `config.toml` の `[station]` の内容を書き込む。

```sh
sqlite3 data/readings.sqlite \
  "SELECT ts, value FROM readings WHERE metric = 'co2_ppm' ORDER BY ts DESC LIMIT 10"
```

## 開発

```sh
uv run pytest
uv run ruff check
uv run ruff format

cd web
pnpm test    # vitest（画面の計算のテスト）
pnpm check   # svelte-check（TypeScript の型チェック）
pnpm build
```

画面のテストは `web/src/lib/` の中に、試すファイルと並べて `○○.test.ts` の名前で置く。
着陸・離陸の分け方、運行状況の行、警報の表示、お知らせの文など、画面を使わない計算だけを試している。
`pnpm exec vitest` なら、ファイルを直すたびにテストをやり直す。

---

[README に戻る](../README.md)
