"""Watch THSR (Taiwan High Speed Rail) seat availability via TDX and send Telegram alerts.

Query and notify only: this script never books tickets or touches the THSR booking site.
"""

import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

TDX_TOKEN_URL = "https://tdx.transportdata.tw/auth/realms/TDXConnect/protocol/openid-connect/token"
TDX_API = "https://tdx.transportdata.tw/api/basic/v2/Rail/THSR"
BOOKING_URL = "https://irs.thsrc.com.tw/IMINT/"
TAIPEI = timezone(timedelta(hours=8))
MAX_DAYS_AHEAD = 27  # TDX seat data covers today plus the next 27 days

STATIONS = {
    "南港": "0990",
    "台北": "1000",
    "板橋": "1010",
    "桃園": "1020",
    "新竹": "1030",
    "苗栗": "1035",
    "台中": "1040",
    "彰化": "1043",
    "雲林": "1047",
    "嘉義": "1050",
    "台南": "1060",
    "左營": "1070",
}
STATUS_TEXT = {"O": "尚有座位", "L": "座位有限", "X": "已無座位"}
SEAT_FIELD = {"standard": "StandardSeatStatus", "business": "BusinessSeatStatus"}
SEAT_NAME = {"standard": "標準車廂", "business": "商務車廂"}


def http_json(url: str, data: bytes | None = None, headers: dict | None = None) -> dict | list:
    request = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def get_token(client_id: str, client_secret: str) -> str:
    body = urllib.parse.urlencode(
        {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        }
    ).encode()
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    return http_json(TDX_TOKEN_URL, body, headers)["access_token"]


def fetch_seats(token: str, origin: str, dest: str, train_date: str) -> list[dict]:
    url = f"{TDX_API}/AvailableSeatStatus/Train/OD/{origin}/to/{dest}/TrainDate/{train_date}"
    data = http_json(f"{url}?$format=JSON", headers={"Authorization": f"Bearer {token}"})
    return data["AvailableSeats"]


def fetch_departures(token: str, origin: str, dest: str, train_date: str) -> dict[str, str]:
    """Map train number to departure time (HH:MM) from the origin station."""
    url = f"{TDX_API}/DailyTimetable/OD/{origin}/to/{dest}/{train_date}?$format=JSON"
    rows = http_json(url, headers={"Authorization": f"Bearer {token}"})
    return {
        row["DailyTrainInfo"]["TrainNo"]: row["OriginStopTime"]["DepartureTime"] for row in rows
    }


def matching_trains(watch: dict, seats: list[dict], departures: dict[str, str]) -> list[dict]:
    """Return trains in the watch's train list or time window that have seats (O or L)."""
    field = SEAT_FIELD[watch.get("seat", "standard")]
    wanted_trains = {str(no).zfill(4) for no in watch.get("trains", [])}
    start = watch.get("depart_after", "00:00")
    end = watch.get("depart_before", "23:59")
    hits = []
    for train in seats:
        train_no = train["TrainNo"]
        depart = departures.get(train_no, "")
        if wanted_trains:
            if train_no.zfill(4) not in wanted_trains:
                continue
        elif not depart or not start <= depart <= end:
            continue
        status = train.get(field, "X")
        if status in ("O", "L"):
            hits.append({"train_no": train_no, "depart": depart, "status": status})
    return sorted(hits, key=lambda hit: hit["depart"])


def watch_key(watch: dict, train_no: str) -> str:
    return (
        f"{watch['date']}|{watch['from']}|{watch['to']}|{watch.get('seat', 'standard')}|{train_no}"
    )


def format_message(watch: dict, hits: list[dict]) -> str:
    lines = [
        f"高鐵有位了：{watch['date']} {watch['from']} → {watch['to']}"
        f"（{SEAT_NAME[watch.get('seat', 'standard')]}）"
    ]
    for hit in hits:
        lines.append(f"・{hit['train_no']} 車次 {hit['depart']} 開，{STATUS_TEXT[hit['status']]}")
    lines.append(f"官方訂票：{BOOKING_URL}")
    return "\n".join(lines)


def send_telegram(bot_token: str, chat_id: str, text: str) -> None:
    body = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    http_json(f"https://api.telegram.org/bot{bot_token}/sendMessage", body)


def is_active(watch: dict, today: date) -> bool:
    train_date = date.fromisoformat(watch["date"])
    return today <= train_date <= today + timedelta(days=MAX_DAYS_AHEAD)


def run(config: dict, state: dict, token: str, notify, today: date) -> dict:
    """Check every active watch and notify for trains that newly have seats.

    A train is reported once when seats appear, and again only after it sells out and frees up.
    Returns the new state: the keys of trains that currently have seats.
    """
    new_state = {}
    for watch in config["watches"]:
        if not is_active(watch, today):
            print(f"略過 {watch['date']}：不在今天到 {MAX_DAYS_AHEAD} 天後的查詢範圍內")
            continue
        origin, dest = STATIONS[watch["from"]], STATIONS[watch["to"]]
        seats = fetch_seats(token, origin, dest, watch["date"])
        departures = fetch_departures(token, origin, dest, watch["date"])
        hits = matching_trains(watch, seats, departures)
        fresh = [hit for hit in hits if watch_key(watch, hit["train_no"]) not in state]
        for hit in hits:
            new_state[watch_key(watch, hit["train_no"])] = hit["status"]
        print(
            f"{watch['date']} {watch['from']}→{watch['to']}：{len(hits)} 班有位，{len(fresh)} 班是新的"
        )
        if fresh:
            notify(format_message(watch, fresh))
    return new_state


def main() -> int:
    here = Path(__file__).parent
    config = json.loads((here / "config.json").read_text(encoding="utf-8"))
    state_path = Path(os.environ.get("STATE_FILE", here / "state.json"))
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}

    token = get_token(os.environ["TDX_CLIENT_ID"], os.environ["TDX_CLIENT_SECRET"])
    bot_token, chat_id = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
    today = datetime.now(TAIPEI).date()

    new_state = run(
        config, state, token, lambda text: send_telegram(bot_token, chat_id, text), today
    )
    state_path.write_text(json.dumps(new_state, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
