from datetime import date
from unittest import mock

import monitor

SEATS = [
    {"TrainNo": "0603", "StandardSeatStatus": "O", "BusinessSeatStatus": "X"},
    {"TrainNo": "0607", "StandardSeatStatus": "X", "BusinessSeatStatus": "L"},
    {"TrainNo": "0611", "StandardSeatStatus": "L", "BusinessSeatStatus": "O"},
    {"TrainNo": "0615", "StandardSeatStatus": "O", "BusinessSeatStatus": "O"},
]
DEPARTURES = {"0603": "06:30", "0607": "07:15", "0611": "08:00", "0615": "11:00"}
WATCH = {
    "date": "2026-12-24",
    "from": "台北",
    "to": "左營",
    "depart_after": "07:00",
    "depart_before": "10:00",
}


def test_time_window_keeps_only_trains_with_seats():
    hits = monitor.matching_trains(WATCH, SEATS, DEPARTURES)
    assert [hit["train_no"] for hit in hits] == ["0611"]


def test_business_seat_uses_business_status():
    hits = monitor.matching_trains({**WATCH, "seat": "business"}, SEATS, DEPARTURES)
    assert [hit["train_no"] for hit in hits] == ["0607", "0611"]


def test_train_list_ignores_time_window_and_accepts_short_numbers():
    watch = {**WATCH, "trains": [603, "0607"]}
    hits = monitor.matching_trains(watch, SEATS, DEPARTURES)
    assert [hit["train_no"] for hit in hits] == ["0603"]


def test_watch_outside_tdx_range_is_inactive():
    today = date(2026, 11, 30)
    assert monitor.is_active({"date": "2026-12-27"}, today)
    assert not monitor.is_active({"date": "2026-12-28"}, today)
    assert not monitor.is_active({"date": "2026-11-29"}, today)


def run_once(state):
    sent = []
    config = {"watches": [WATCH]}
    with (
        mock.patch.object(monitor, "fetch_seats", return_value=SEATS),
        mock.patch.object(monitor, "fetch_departures", return_value=DEPARTURES),
    ):
        new_state = monitor.run(config, state, "token", sent.append, date(2026, 11, 30))
    return new_state, sent


def test_notifies_once_until_train_sells_out_again():
    state, sent = run_once({})
    assert len(sent) == 1
    assert "0611" in sent[0] and monitor.BOOKING_URL in sent[0]

    state, sent = run_once(state)
    assert sent == []

    state, sent = run_once({})
    assert len(sent) == 1
