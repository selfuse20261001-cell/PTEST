# 高鐵餘票監控

定時查詢交通部 TDX 的高鐵剩餘座位資料，你要的車次一有位就用 Telegram 通知你，附官方訂票連結。
只查詢、只通知，不會自動訂票，也不會碰高鐵訂票網站。

## 能查到什麼

- 範圍：今天到 27 天後的列車（TDX 的資料範圍，大約就是高鐵開放訂位的期間）。
- 更新頻率：今天的車每 10 分鐘更新；明天以後的車 TDX 每天只在 10:00、16:00、22:00 更新三次。
- 狀態只有三種：尚有座位、座位有限、已無座位，沒有確切張數。
- 每班車有位時只通知一次；如果後來賣完又釋出，會再通知。

## 設定步驟

1. **申請 TDX 金鑰**：到 <https://tdx.transportdata.tw/> 註冊會員，登入後在「會員中心 → 資料服務 → API 金鑰」
   建立金鑰，記下 Client Id 和 Client Secret。
2. **建立 Telegram 機器人**：在 Telegram 找 `@BotFather`，傳 `/newbot` 取得 bot token。
   接著先對你的機器人傳一句話，再打開 `https://api.telegram.org/bot<你的token>/getUpdates`，
   找到 `"chat":{"id":...}` 裡的數字，那就是 chat id。
3. **填入 GitHub Secrets**：repo 的 Settings → Secrets and variables → Actions → New repository secret，
   新增 `TDX_CLIENT_ID`、`TDX_CLIENT_SECRET`、`TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID` 四個。
4. **編輯 `config.json`** 設定要盯的車（見下方）。
5. 合併到預設分支後，GitHub Actions 每 10 分鐘自動跑一次。也可以在 Actions 頁籤手動按 Run workflow 測試。

## config.json

```json
{
  "watches": [
    {"date": "2026-12-24", "from": "台北", "to": "左營", "depart_after": "07:00", "depart_before": "10:00"},
    {"date": "2026-12-27", "from": "左營", "to": "台北", "trains": ["0662", "0666"], "seat": "business"}
  ]
}
```

- `date`：乘車日期。
- `from` / `to`：南港、台北、板橋、桃園、新竹、苗栗、台中、彰化、雲林、嘉義、台南、左營。
- 指定車次用 `trains`；不指定車次就用 `depart_after` / `depart_before` 設出發時段。
- `seat`：`standard`（標準車廂，預設）或 `business`（商務車廂）。

## 本機執行

```bash
export TDX_CLIENT_ID=... TDX_CLIENT_SECRET=... TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=...
python3 thsr-monitor/monitor.py
python3 -m pytest thsr-monitor -q   # 測試
```

只用 Python 標準函式庫，不需要安裝套件。
