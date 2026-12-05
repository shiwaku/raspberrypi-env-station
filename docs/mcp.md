# AI から読む（MCP）

`env-mcp` は、env-dashboard が返している値を Claude などの AI から読めるようにする MCP サーバー。「今の CO2 は？」「昼から温度はどう変わった？」「羽田に降りてくる便はいくつ？」「みちびきの衛星はいくつ見えている？」と聞くと、AI がこの道具を呼んで答える。

| 道具 | 返すもの |
|---|---|
| `current_readings` | CO2・温度・湿度の最新値と、設置場所 |
| `reading_history` | 1 指標の直近の推移（最大 48 点に間引く）と、最小・最大・平均（既定 24 時間、最大 7 日） |
| `weather` | 拠点ごとの天気予報と警報・注意報 |
| `transit` | 航空便と鉄道の運行状況 |
| `aircraft` | 空港のまわりを飛ぶ機体（近い順、既定 50km）と、地上・降下中・上昇中の機数。地上の機体は `include_ground` を付けたときだけ並べる |
| `qzss` | みちびきの災危通報。最後に受けた時刻、24 時間の件数、表示板に出している通報 |
| `gnss` | GNSS の受信のようす。衛星の種類ごとの数と番号、測位の状態と位置。衛星ごとの仰角などは `include_satellites` を付けたときだけ並べる |

- 読むだけで、計測や設定を変える道具はない
- Pi の中で `http://127.0.0.1:8080` の env-dashboard を読む（`--url` で変えられる）。env-dashboard が動いていないと、道具はエラーを返す
- 標準入出力で話すので、Pi をネットワークに開かなくてよい。AI を動かす PC からは SSH 越しに起動する。パスワードを聞かれると止まるので、鍵で入れるようにしておく
- Python の標準ライブラリだけで書いていて、追加で入れるものはない（`uv sync` で `.venv/bin/env-mcp` ができる）

Claude Code に登録する（PC で作業。`pi.local` は Pi のホスト名に置き換える）:

```sh
claude mcp add env-station -- ssh pi.local raspberrypi-env-station/.venv/bin/env-mcp
```

Claude Desktop などの設定ファイルに書く場合:

```json
{
  "mcpServers": {
    "env-station": {
      "command": "ssh",
      "args": ["pi.local", "raspberrypi-env-station/.venv/bin/env-mcp"]
    }
  }
}
```

PC で動かしている env-dashboard を試しに読むときは、`uv run env-mcp --url http://127.0.0.1:8080` を登録する。

---

[README に戻る](../README.md)
