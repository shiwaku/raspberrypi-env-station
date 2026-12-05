# 災危通報の受信

デコードと表示は [qzss_dcr](https://github.com/fractional-n/qzss_dcr)（MIT）に任せる。このリポジトリには含めず、別に clone して動かす。

MAX-M10S は I2C でつなぐので、I2C（0x42）から読んだデータを `localhost:2101` の TCP に流す中継プログラムを Pi で動かし、qzss_dcr は TCP 入力で受け取る。qzss_dcr が送る L1S の設定も、同じ中継を通って MAX-M10S に書き込まれる。中継プログラムは `gnss-relay` で、バイト列を加工せずに両方向へ流す。

```sh
# 1. 中継プログラム（127.0.0.1:2101 で待ち受ける）
uv run gnss-relay          # 先に uv sync --extra pi をしておく

# 2. 別の端末で qzss_dcr（L1S を有効にする設定も送る）。ホームに clone する（自動起動の設定がこの場所を前提にしている）
cd ~
git clone https://github.com/fractional-n/qzss_dcr.git
cd qzss_dcr
python3 -m venv .venv && .venv/bin/pip install 'azarashi>=0.17.1,<0.18' pyserial
.venv/bin/python qzss_dcr.py --tcp localhost:2101 --configure-m10 --ubx-port I2C
```

- `gnss-relay` は受信機を 0.05 秒ごとに読む。受信機は 1.5 秒読まれないと出力を止めるので、qzss_dcr がつながっていなくても読み続ける
- I2C の読み書きに失敗しても（配線の抜き差しなど）止まらず、qzss_dcr とつないだままやり直す
- qzss_dcr の作者が用意した記録データ（`samples/demo_l1s.ubx`・`demo_dcx.ubx`）を偽の受信機から流し、中継を通して MT43・MT44 が日本語になること、`--configure-m10` の設定がそのまま受信機側へ届くことを確かめた。実機では 2026-11-30 に初めて受信し、いまは自動起動で受け続けている

`--configure-m10` の設定は MAX-M10S の RAM にだけ書かれ、電源を切ると消える。起動のたびに付けるか、`--persist` で BBR（バックアップ用のメモリ）にも書く。自動起動の設定（`deploy/systemd/qzss-dcr.service`）では、起動のたびに付けている。

表示板には、`config.toml` に `[qzss]` を書くと出す（`config.example.toml` を参照）。`env-dashboard` が `data/qzss_dcr/` の今日と昨日のファイルを読み、同じ通報（`message_id`）を 1 つにまとめる。

- 本文に `keywords`（「東京」「石狩」など）のどれかがある通報を、受信から `hours` 時間（既定 6）のあいだお知らせの先頭に赤く流す。日本中の通報が届くので、拠点に関係するものだけにしている
- 海上警報は出さない。南海トラフ地震に関連する情報は `keywords` に関係なく出す。訓練の通報は出さない
- 地図の右上の時刻の下に、最後に通報を受けた時刻と 24 時間の件数を出す。通報は何かあったときだけ流れるので、時刻が進まないのはふつう（平常時は「通報なし」もありうる）

アンテナは南向きの窓際に置く。静止軌道の QZS-3 が南の空にいるため。みちびきが見えていれば、災危通報の枠（MT43 と MT44）はそれぞれ 4 秒ごとに届く。平常時は中身のない通報なので、画面には何も出ない。配信される情報と頻度、ネット配信との違い、法的な位置づけ、L1S 信号の仕様、訓練配信の日程は [みちびき災危通報の整理](https://shiwaku.github.io/raspberrypi-env-station/qzss-dcr.html)（元ファイルは [docs/qzss-dcr.html](qzss-dcr.html)）にまとめた。

## 衛星と位置の表示

`gnss-relay` は中継しながら、受信機の NMEA（GSV・GSA・GGA）から衛星と位置の要約を作り、5 秒ごとに `data/gnss/status.json` に書く（`--status-file` で場所を変えられる。空にすると書かない）。中継するバイト列は変えないので、qzss_dcr の受信は邪魔しない。

- `env-dashboard` が `/api/gnss` で返し、表示板の「衛星」のページに出す（ファイルがあるときだけページが出る）
- 空の図：受信機に見えている衛星の方角と高さ。色は種類（GPS・みちびき・Galileo・BeiDou・GLONASS・SBAS）
- 種類ごとの数と番号（G05・J02 など）。塗りつぶしは測位に使っている衛星、枠だけは追尾している衛星、薄いのは見えているが追尾していない衛星
- 受信機で求めた位置（緯度・経度・高さ）と測位の状態
- MAX-M10S は同時に 4 種類までしか使えない。既定は GPS・Galileo・BeiDou・みちびきで、GLONASS は使っていない
- 要約が 30 秒より古いと「受信機からデータが届いていません」と出す
- 位置は Pi を置いている場所なので、画面を写真に撮って配るときは気をつける

---

[README に戻る](../README.md)
