# Raspberry Pi の準備と配線

## 配線

はんだ付けはしない。Pi の GPIO には SCD40 の付属ケーブル（150mm、Pi 側がメスのソケット）を 1 本だけ差し、その先に Qwiic で機材を数珠つなぎにする。電源を切ってから配線する。

```
Pi GPIO 1・3・5・6 番 ─(SCD40 付属ケーブル 150mm)─ MAX-M10S ─(Qwiic ケーブル 100mm)─ SCD40（CN1）
```

| ケーブルの線 | Raspberry Pi（物理ピン） |
|---|---|
| 赤 3.3V | 3.3V（1 番） |
| 青 SDA | GPIO2 / SDA（3 番） |
| 黄 SCL | GPIO3 / SCL（5 番） |
| 黒 GND | GND（6 番） |

MAX-M10S（I2C 0x42）と SCD40（0x62）は同じ I2C の線を共有する。アドレスが違うので混ざらない。アンテナは MAX-M10S の SMA 端子に差し、窓際に置く。アンテナのケーブルは 3m なので、窓際から Pi まで 3m 以内に置く。

- GPIO の 40 本のピンは、基板の長い辺の端に 2 列で並ぶ。1 番は USB・LAN 端子から遠い端で、基板の内側の列にある（裏から見るとハンダが四角）。内側の列が奇数、端の列が偶数
- 端の列の 1 番側の 2 本（2 番・4 番）は 5V。センサーの電源をここに差すと壊れる
- 線の色は Qwiic の標準（黒 GND・赤 3.3V・青 SDA・黄 SCL）。SCD40 の基板の G・+・D・C の印字と見比べて確かめる
- 向きのわかる図は[設計図の配線](https://shiwaku.github.io/raspberrypi-env-station/design.html)にある

## Raspberry Pi の準備

### Tera Term の鍵を作る（PC で作業）

Pi には PC から SSH で入る。ここでは Tera Term を使うが、PowerShell の `ssh` でもよい（下の「PowerShell で Pi に入る」）。パスワードでは入れないようにし、鍵の認証だけを許す。

1. Tera Term を起動し、「設定」→「SSH 鍵生成」を開く。
2. 鍵の種類に **ED25519** を選んで「生成」を押す。
3. 鍵のパスフレーズを入れ、「公開鍵の保存」で `id_ed25519.pub` を、「秘密鍵の保存」で `id_ed25519` を保存する。秘密鍵は PC から外に出さない。

### OS を microSD に書き込む（PC で作業）

1. [Raspberry Pi Imager](https://www.raspberrypi.com/software/) で「Raspberry Pi 4」「Raspberry Pi OS (64-bit)」（デスクトップ付き）を選ぶ。モニターにダッシュボードを映すので Lite ではなくデスクトップ版にする。
2. 設定の編集で、ホスト名・ユーザー名とパスワード・Wi-Fi を入れる。
3. 同じ画面のサービス（リモートアクセス）の欄で SSH を有効にし、**公開鍵認証のみを許可**を選んで、`id_ed25519.pub` の中身（1 行）を貼る。パスワード認証は有効にしない。
4. 書き込んだ microSD を Pi に挿し、モニター・USB キーボード・マウスをつないで電源を入れる。最初の起動とアドレスの確認は Pi の画面で行う。

### Tera Term で Pi に入る

1. Pi の画面でターミナルを開き、`hostname -I` で Pi の IP アドレスを調べる。
2. PC の Tera Term で「ファイル」→「新しい接続」を開き、ホストにその IP アドレス、サービスに SSH（ポート 22）を入れて接続する。
3. 認証の画面でユーザー名を入れ、「RSA/DSA/ECDSA/ED25519 鍵を使う」を選んで `id_ed25519` を指定し、鍵のパスフレーズを入れる。
4. 入れたら、パスワードでは入れない設定になっているか確かめる（`passwordauthentication no` と出れば OK）。

```sh
sudo sshd -T | grep -i passwordauthentication
```

- 共用 Wi-Fi が端末どうしの通信を遮断している（クライアント分離）と、PC から Pi に届かない。そのときは運営者に相談するか、PC と Pi を LAN ケーブルで直接つなぐ
- IP アドレスは再起動などで変わることがある。つながらなくなったら Pi の画面で `hostname -I` を見直す

### PowerShell で Pi に入る（Tera Term の代わり）

Tera Term は必須ではない。Windows には `ssh` が最初から入っていて、PowerShell から同じ鍵で入れる。Tera Term で保存した ED25519 の秘密鍵は OpenSSH の形式なので、そのまま使える。

```powershell
ssh -i $HOME\.ssh\id_ed25519 raspi-en@envstation.local   # 名前で見つからないときは IP アドレスにする
```

- 鍵は `C:\Users\<PC のユーザー名>\.ssh\` に置く。`UNPROTECTED PRIVATE KEY FILE` と断られたら、鍵を自分だけが読めるようにする

  ```powershell
  icacls $HOME\.ssh\id_ed25519 /inheritance:r /grant:r "${env:USERNAME}:R"
  ```

- 毎回の入力を短くするには、`$HOME\.ssh\config` に次を書く。以後は `ssh envstation` で入れる

  ```text
  Host envstation
      HostName envstation.local
      User raspi-en
      IdentityFile ~/.ssh/id_ed25519
  ```

PC のブラウザで表示板を見るときは、ポート転送をつけて入る。つないでいるあいだ、PC で `http://localhost:8080` を開くと Pi の表示板が出る（Pi の Web サーバーは Pi の中からしか開けないので、SSH の中を通す）。

```powershell
ssh -L 8080:127.0.0.1:8080 envstation
```

Tera Term でも、「設定」→「SSH 転送」でローカルのポート 8080 をリモートの `127.0.0.1` のポート 8080 へ転送すれば同じことができる。大型モニターを Pi に直接つないで映すときは、SSH は要らない。

### 先に会社や自宅で動かしてみる

コワーキングに置く前に、会社や自宅の Wi-Fi で計測と SSH を確かめてよい。Imager の Wi-Fi 欄には、最初に使う場所の Wi-Fi を入れる。

場所を移すときは、移す前に次の場所の Wi-Fi を Pi に登録しておく。Pi の画面右上の Wi-Fi アイコンから選んでもよい。登録した Wi-Fi は、見つかれば自動でつながる。

```sh
sudo nmcli dev wifi connect "<SSID>" --ask     # パスワードを聞かれる
nmcli connection show                          # 登録済みの Wi-Fi の一覧
```

IP アドレスは場所ごとに変わるので、移したら Pi の画面で `hostname -I` を見て、Tera Term や `ssh` の接続先を変える。

### コワーキングの共用 Wi-Fi で使う

設置場所はコワーキングスペースの一室で、Wi-Fi は施設の共用回線を使う。つなぐ前に運営者に次を確かめておく。

- 端末の登録（MAC アドレスの申請）が必要か。ブラウザでログインする方式（キャプティブポータル）だと、つなぐときに Pi の画面でログインし直す必要がある
- 認証方式。WPA2/WPA3-Personal なら Imager の設定欄で足りる。WPA2-Enterprise（ID とパスワードで入る方式）なら、別に設定が要る
- 常時接続する機器を置いてよいか
- 端末どうしの通信が遮断されていないか（クライアント分離）。遮断されていると PC から Pi に SSH で入れない

共用回線にはほかの入居者の機器も載るので、Pi が受け付ける接続は SSH だけにし、それも鍵がないと入れないようにする。

- SSH は鍵の認証だけを許す（パスワード認証は無効）。秘密鍵のある PC からだけ入れる（Tera Term でも PowerShell の `ssh` でもよい）
- ダッシュボードの Web サーバーは `127.0.0.1` だけで待ち受け、Pi 自身の画面からだけ開く
- Wi-Fi は外向きの通信（気象庁 XML・ナウキャスト・背景地図・交通情報の取得、OS の更新）だけに使う
- 背景地図は国土地理院の[地理院タイル](https://maps.gsi.go.jp/development/ichiran.html)の淡色地図・標準地図・シームレス空中写真を切り替えて使う（画像タイル、API キー不要、既定は淡色地図）。Pi には置かず、Chromium が直接読む。地図に「地理院タイル」の出典を表示する

### 大型モニターにつなぐ

Pi 4 の映像出力は micro-HDMI。**micro-HDMI to HDMI ケーブル**でモニターの HDMI 入力につなぐ。電源（USB-C）の隣の端子（HDMI0）を使う。

- 画面は 60 インチ以上を想定。4K の画面でも、Pi からは 1920×1080 で出してテレビ側で拡大させる。4K で出すと地図の描画が重くなり、文字も小さくなる
- 長さは 5m 程度までなら普通のケーブルで足りる。それ以上はアクティブケーブルを使う
- 画面が自動で消えないよう、`sudo raspi-config` の Display Options → Screen Blanking を無効にする
- テレビを使う場合は次も確認する
  - 無操作や無信号で電源が切れる設定（無操作電源オフ・オートパワーオフ）を切る
  - 画面の端が欠けるときは、テレビの画面サイズ設定を「全画素表示」「ジャストスキャン」などにする
  - 有機 EL は同じ画面を出し続けると焼き付くことがある。液晶ならまず問題ない。有機 EL なら夜間は画面を消す
- ダッシュボードは 3〜5m 離れて読める文字の大きさで作る（CO2 の現在値は大きく、細かい表は載せない）
- ダッシュボードは起動時に Chromium の全画面表示（キオスク表示）で開く（下の「起動時に自動で動かす」を参照）

### I2C を有効にする（Pi で作業）

```sh
# Interface Options → I2C → Yes
sudo raspi-config
sudo reboot

# SCD40 が見えるか確認（62 が表示されれば OK。MAX-M10S をつないだ後は 42 も出る）
sudo apt install -y i2c-tools
i2cdetect -y 1

# uv を入れる
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## 使い方（CO2・温度・湿度）

```sh
uv sync --extra pi
cp config.example.toml config.toml   # [station] の緯度経度を設置場所に合わせる

uv run env-station --once            # 1 回だけ計測して表示
uv run env-station                   # interval_s ごとに計測し続ける（Ctrl+C で終了）
```

実機がない PC では `uv sync` してから `uv run env-station --fake` でダミー値を記録できる。

## 起動時に自動で動かす

停電や再起動のあとも、人の操作なしで計測・ダッシュボード・受信が再開するようにする。上の手順で `uv sync --extra pi`・`config.toml`・`web/build` を用意してから実行する。

```sh
cd ~/raspberrypi-env-station
deploy/install.sh               # 計測・ダッシュボード・キオスク表示
deploy/install.sh --with-gnss   # MAX-M10S をつなぎ、~/qzss_dcr を用意してから。中継と災危通報の受信も足す
sudo reboot
```

- `deploy/systemd/` のユニットを systemd のユーザーサービスとして入れる。ログインしていなくても起動時に動くよう、linger を有効にする（初回だけ sudo を使う）
  - `env-station`：計測
  - `env-dashboard`：ダッシュボードの配信（127.0.0.1:8080）
  - `gnss-relay`：MAX-M10S の I2C と TCP の中継
  - `qzss-dcr`：災危通報の受信。通報は `data/qzss_dcr/日付.jsonl` に追記する
- どれも止まったら自動で起動し直す
- デスクトップにログインすると、`deploy/kiosk/start-kiosk.sh` が env-dashboard の起動を待ってから Chromium を全画面で開く（`~/.config/autostart/env-kiosk.desktop` から起動）。抜けるときは Alt+F4
- リポジトリは `~/raspberrypi-env-station` に置く。ユニットファイルがこの場所を前提にしている
- 手で `uv run env-station` などを動かしているときは止めてから実行する。I2C やポートを取り合う
- ユニットファイルを直したら、もう一度 `deploy/install.sh` を実行すると反映される
- 画面を作り直して `web/build` を再ビルドしたときは、サービスの再起動はいらない。表示板が 2 分ごとに確かめて、2 分ほどで自分で読み直す
- `config.toml` を直したときは `systemctl --user restart env-dashboard` する。表示板はこれも 2 分ほどで気づいて読み直す。F5 を押さなくてよい。固定したページと選んだカメラはそのまま残る

```sh
systemctl --user status env-station env-dashboard   # 動いているか
journalctl --user -u env-station -f                 # ログ
systemctl --user restart env-station env-dashboard  # config.toml を変えたあと
```

## 電源の切り方・入れ方

Raspberry Pi 4 には電源ボタンがない。いきなり電源ケーブルを抜くと、microSD の中身（計測の記録など）が壊れることがあるので、先に Pi を止めてから抜く。

1. Pi に入って（Tera Term でも PowerShell の `ssh` でもよい）、止める

   ```sh
   sudo shutdown -h now
   ```

2. Pi の緑のランプが点滅しなくなるまで待つ（10〜20 秒ほど）。赤のランプはついたままでよい
3. 電源ケーブルを抜く

入れるときは電源ケーブルを差すだけ。計測・表示板・衛星の中継・災危通報の受信は自動で動き出す。SSH で入るのは 1〜2 分待ってからにする。

再起動するときは `sudo reboot`。配線を抜き差しするときは、必ず電源を切ってから行う。

## 注意

- SCD40 の CO2 保証範囲は 400〜2000 ppm。電源投入直後の数分は値が安定しない。
- SCD40 は自動補正（ASC）が既定で有効。週に 1 回は外気程度（約 400 ppm）まで下がる前提で補正される。夜間や週末に無人になる部屋なら条件を満たしやすい。
- SCD40 の温度は自己発熱や Pi の熱で高めに出る。センサーは Pi から離して置く。
- 災危通報の表示は参考情報。避難などの判断は公的機関の発表に従う。

---

[README に戻る](../README.md)
