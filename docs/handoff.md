# 引き継ぎ（2026-12-05）

## 終わっていること

- Pi（Raspberry Pi 4、Raspberry Pi OS Trixie、ホスト名 `envstation`、ユーザー `raspi-en`）のセットアップを焼き直して完了。家の Wi-Fi に接続済み
- 配線：Pi → MAX-M10S（SparkFun 18037、I2C 0x42）→ SCD40（0x62）を Qwiic でつないでいる。アンテナ（Quectel YG0035AA）は窓ぎわ
- みちびきの災危通報を実機で受信済み：2026-11-30 20:31:35、PRN184、海上風警報。
  gnss-relay を動かしたうえで、次のコマンドを手で実行した（systemd ではまだ動かしていない）

  ```sh
  .venv/bin/python qzss_dcr.py --tcp localhost:2101 --configure-m10 --ubx-port I2C
  ```

- PR #35（空港のまわりの飛行機）と PR #42（MCP サーバー env-mcp）はマージ済み

## 次にやること

1. Pi の IP アドレスを利用者に聞く（`hostname -I`）。焼き直し後の Pi に Claude 用の公開鍵（作業用 PC の `~/.ssh/envstation_claude.pub`）が入っているかはまだ確かめていない。入っていなければ入れ方を案内する
2. モバイルモニターを借りてきている。Pi 4 の映像出力は micro HDMI。モニターの電源は Pi と分ける
3. Pi で表示板（env-dashboard）を動かす
   - `config.toml` に `[[dashboard.offices]]`（天気つき）、`[transit]`（ODPT のトークン）、`[aircraft]` を `config.example.toml` から写す
   - `web/` をビルドする
   - `deploy/install.sh --with-gnss` で systemd と全画面表示を設定する（#10・#11）
   - 気象庁・ODPT・ADS-B からの取得はパソコンでは確かめた。Pi ではまだ。取得のコードは env-dashboard の中にあり、Pi 用に書き直すところはない
4. コワーキングに持っていく前に、Pi のログインパスワードと鍵のパスフレーズを変える

## まだ決まっていないこと

- #6 に受信の結果をコメントして閉じるか（利用者の返事待ち）
- 東京オフィスの正確な位置
- ライブカメラ

## 利用者とのやりとりで気をつけること

- 説明は短く、専門用語を避けたやさしい日本語にする。長い説明は「わからない」と言われた
- PR・コミット・issue は日本語で書く
