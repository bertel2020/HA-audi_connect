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
