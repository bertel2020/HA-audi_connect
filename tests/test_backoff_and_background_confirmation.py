"""Retry-After handling and confirmations that no longer block the command."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from custom_components.ha_audi_connect.audi_api import (
    MAX_RETRY_AFTER,
    AudiAPI,
    parse_retry_after,
)
from custom_components.ha_audi_connect.audi_services import AudiService


def test_retry_after_in_seconds_and_as_a_date():
    assert parse_retry_after("120") == 120
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    date = (now + timedelta(seconds=90)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    assert parse_retry_after(date, now=now) == 90
    assert parse_retry_after("Mon, 01 Jan 2001 00:00:00 GMT", now=now) == 0


def test_retry_after_nonsense_and_extremes():
    assert parse_retry_after(None) is None
    assert parse_retry_after("soon") is None
    assert parse_retry_after("-5") == 0
    assert parse_retry_after("999999") == MAX_RETRY_AFTER


def test_a_429_with_retry_after_pauses_the_client():
    api = AudiAPI(session=None)
    assert api.rate_limit_wait() == 0
    api._note_rate_limit("60")
    assert 55 < api.rate_limit_wait() <= 60
    # A shorter later answer must not shorten a pause already granted.
    api._note_rate_limit("5")
    assert api.rate_limit_wait() > 5


def test_a_429_without_the_header_pauses_nothing():
    api = AudiAPI(session=None)
    api._note_rate_limit(None)
    assert api.rate_limit_wait() == 0


def _service():
    return AudiService(AudiAPI(session=None), "DE", None, 1)


def test_background_confirmation_returns_at_once_and_reports_later():
    async def run():
        svc = _service()
        svc.confirm_in_background = True
        seen = []
        gate = asyncio.Event()

        async def confirm(vin, action, request_id, **kw):
            await gate.wait()
            return "confirmed"

        svc._confirm_vehicle_request = confirm
        svc.on_confirmation_done = lambda *a: seen.append(a)
        await svc._confirm("V", "start", "r1", noun="Climatisation")
        assert seen == []  # the command is back, the confirmation is not
        gate.set()
        await asyncio.gather(*svc._confirmations)
        assert seen == [("V", "start", "confirmed")]

    asyncio.run(run())


def test_a_rejection_in_the_background_is_reported_not_raised():
    async def run():
        svc = _service()
        svc.confirm_in_background = True
        seen = []

        async def confirm(*a, **kw):
            raise RuntimeError("Charging stop rejected by the vehicle")

        svc._confirm_vehicle_request = confirm
        svc.on_confirmation_done = lambda *a: seen.append(a)
        await svc._confirm("V", "stop", "r1", noun="Charging")
        await asyncio.gather(*svc._confirmations)
        assert seen == [("V", "stop", "rejected")]

    asyncio.run(run())


def test_without_the_switch_a_rejection_still_raises():
    async def run():
        svc = _service()

        async def confirm(*a, **kw):
            raise RuntimeError("rejected")

        svc._confirm_vehicle_request = confirm
        try:
            await svc._confirm("V", "stop", "r1")
        except RuntimeError:
            return True
        return False

    assert asyncio.run(run()) is True


def test_unload_cancels_running_confirmations():
    async def run():
        svc = _service()
        svc.confirm_in_background = True

        async def confirm(*a, **kw):
            await asyncio.sleep(60)

        svc._confirm_vehicle_request = confirm
        await svc._confirm("V", "start", "r1")
        tasks = list(svc._confirmations)
        svc.cancel_confirmations()
        await asyncio.gather(*tasks, return_exceptions=True)
        return all(t.cancelled() for t in tasks)

    assert asyncio.run(run()) is True


# --- coordinator pacing -------------------------------------------------------------


def _coordinator(wait, data=None, poll=None):
    from types import SimpleNamespace as NS

    from custom_components.ha_audi_connect.coordinator import (
        AudiDataUpdateCoordinator,
    )

    calls = []

    async def refreshed():
        calls.append(1)
        if poll is not None:
            raise poll
        return ["fresh"]

    coordinator = AudiDataUpdateCoordinator.__new__(AudiDataUpdateCoordinator)
    coordinator.account = NS(
        async_refresh_data=refreshed,
        connection=NS(api=NS(rate_limit_wait=lambda: wait)),
    )
    coordinator.data = data
    coordinator.last_cloud_poll_attempt = None
    coordinator.last_cloud_poll_success = None
    coordinator._base_interval = timedelta(minutes=5)
    coordinator.update_interval = timedelta(minutes=5)
    coordinator._update_repair_hints = lambda: None

    async def _no_icons():
        return None

    coordinator._learn_warning_icons = _no_icons
    return coordinator, calls


def test_a_poll_inside_the_pause_keeps_the_data_and_asks_nothing():
    coordinator, calls = _coordinator(wait=600, data=["old"])
    assert asyncio.run(coordinator._async_update_data()) == ["old"]
    assert calls == []
    assert coordinator.update_interval == timedelta(seconds=600)


def test_the_next_poll_waits_for_the_pause_but_never_less_than_the_interval():
    coordinator, _ = _coordinator(wait=900, data=None)
    assert asyncio.run(coordinator._async_update_data()) == ["fresh"]
    assert coordinator.update_interval == timedelta(seconds=900)

    coordinator, _ = _coordinator(wait=30, data=None)
    asyncio.run(coordinator._async_update_data())
    assert coordinator.update_interval == timedelta(minutes=5)


def test_the_interval_returns_to_normal_once_the_pause_is_over():
    coordinator, _ = _coordinator(wait=900, data=["old"])
    asyncio.run(coordinator._async_update_data())
    coordinator.account.connection.api.rate_limit_wait = lambda: 0
    asyncio.run(coordinator._async_update_data())
    assert coordinator.update_interval == timedelta(minutes=5)


def test_the_first_poll_is_made_even_in_a_pause():
    coordinator, calls = _coordinator(wait=600, data=None)
    assert asyncio.run(coordinator._async_update_data()) == ["fresh"]
    assert calls == [1]


def test_a_failing_poll_still_paces_the_next_one():
    coordinator, _ = _coordinator(wait=700, data=None, poll=RuntimeError("429"))
    try:
        asyncio.run(coordinator._async_update_data())
    except Exception:
        pass
    else:
        raise AssertionError("the poll should fail")
    assert coordinator.update_interval == timedelta(seconds=700)
