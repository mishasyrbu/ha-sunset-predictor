"""The coordinator: one `type=next` request per poll, routed to two sensors."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.sunset_predictor.api import SunsetPredictorApiClient
from custom_components.sunset_predictor.const import DOMAIN
from custom_components.sunset_predictor.coordinator import (
    SunsetPredictorCoordinator,
    event_time,
    route_sunset,
)

from .conftest import (
    NEXT_ENTITY,
    SUNRISE_TOMORROW,
    SUNSET_ENTITY,
    SUNSET_TODAY,
    FakeApi,
    prediction,
    setup_integration,
    sunrise_tomorrow,
)

AFTERNOON = "2026-12-30T14:00:00+00:00"  # two hours before the sunset
EVENING = "2026-12-30T20:00:00+00:00"  # four hours after it
SWITCH_AFTER_SUNSET = "2026-12-30T16:33:00+00:00"  # sunset + 31 minutes


async def move_to(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, when: str
) -> None:
    """Move the clock and run the timers that are due."""
    freezer.move_to(when)
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()


def coordinator_of(hass: HomeAssistant) -> SunsetPredictorCoordinator:
    """Return the integration's only coordinator."""
    (coordinator,) = hass.data[DOMAIN].values()
    return coordinator


# ---------- routing ----------


def test_route_sunset_takes_a_sunset_answer() -> None:
    old, new = prediction(score=10), prediction(score=90)
    assert route_sunset(new, old) is new
    assert route_sunset(new, None) is new


def test_route_sunset_keeps_the_last_sunset_on_a_sunrise_answer() -> None:
    old = prediction(score=10)
    assert route_sunset(sunrise_tomorrow(), old) is old
    assert route_sunset(sunrise_tomorrow(), None) is None
    assert route_sunset(None, old) is old


def test_event_time_follows_the_prediction_type() -> None:
    assert event_time(prediction()) == SUNSET_TODAY
    assert event_time(sunrise_tomorrow()) == SUNRISE_TOMORROW
    assert event_time(None) is None


async def test_sunset_answer_feeds_both_sensors_with_one_request(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(AFTERNOON)

    await setup_integration(hass)

    assert api.types == ["next"]
    assert hass.states.get(SUNSET_ENTITY).state == "72"
    assert hass.states.get(NEXT_ENTITY).state == "72"
    assert hass.states.get(NEXT_ENTITY).attributes["prediction_type"] == "sunset"


async def test_sunrise_answer_feeds_only_the_next_sensor(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(AFTERNOON)
    await setup_integration(hass)

    api.next_event = sunrise_tomorrow()
    await move_to(hass, freezer, EVENING)

    # Every poll was a single `type=next` request.
    assert set(api.types) == {"next"}
    next_state = hass.states.get(NEXT_ENTITY)
    assert next_state.state == "55"
    assert next_state.attributes["prediction_type"] == "sunrise"
    assert next_state.attributes["target_date"] == "2026-12-31"
    # The sunset sensor still holds this evening's sunset.
    sunset_state = hass.states.get(SUNSET_ENTITY)
    assert sunset_state.state == "72"
    assert sunset_state.attributes["prediction_type"] == "sunset"
    assert sunset_state.attributes["target_date"] == "2026-12-30"


async def test_first_start_at_night_asks_for_the_sunset_too(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(EVENING)
    api.next_event = sunrise_tomorrow()
    api.sunset = prediction(score=64)

    await setup_integration(hass)

    assert api.types == ["next", None]
    assert hass.states.get(NEXT_ENTITY).state == "55"
    assert hass.states.get(SUNSET_ENTITY).state == "64"

    # Later polls at night are one request again.
    api.calls.clear()
    await move_to(hass, freezer, "2026-12-30T22:00:00+00:00")
    assert api.types == ["next"]
    assert hass.states.get(SUNSET_ENTITY).state == "64"


# ---------- the API refuses type=next ----------


@pytest.mark.parametrize("status", [400, 404, 422])
async def test_refused_next_event_falls_back_to_the_sunset(
    hass: HomeAssistant,
    api: FakeApi,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    status: int,
) -> None:
    freezer.move_to(AFTERNOON)
    api.next_status = status
    api.sunset = prediction(score=64)

    with caplog.at_level(logging.WARNING):
        await setup_integration(hass)

    assert api.types == ["next", None]
    assert hass.states.get(SUNSET_ENTITY).state == "64"
    assert hass.states.get(NEXT_ENTITY).state == "unavailable"
    assert caplog.text.count("The next sun event is unavailable") == 1

    # For the next six hours each poll is one plain request.
    api.calls.clear()
    api.sunset = prediction(score=66)
    await move_to(hass, freezer, "2026-12-30T16:00:00+00:00")
    await move_to(hass, freezer, "2026-12-30T18:00:00+00:00")
    assert api.types == [None, None]
    assert hass.states.get(SUNSET_ENTITY).state == "66"

    # Then it asks again. A second refusal is not a second warning.
    api.calls.clear()
    with caplog.at_level(logging.WARNING):
        await move_to(hass, freezer, "2026-12-30T20:00:00+00:00")
    assert api.types == ["next", None]
    assert hass.states.get(NEXT_ENTITY).state == "unavailable"
    assert caplog.text.count("The next sun event is unavailable") == 1

    # Six hours later the API answers, and the sensor comes back.
    api.next_status = 200
    api.next_event = sunrise_tomorrow()
    await move_to(hass, freezer, "2026-12-30T22:00:00+00:00")
    await move_to(hass, freezer, "2026-12-31T00:00:00+00:00")
    api.calls.clear()
    await move_to(hass, freezer, "2026-12-31T02:00:00+00:00")
    assert api.types == ["next"]
    assert hass.states.get(NEXT_ENTITY).state == "55"
    assert hass.states.get(SUNSET_ENTITY).state == "66"


async def test_invalid_key_is_an_auth_failure_after_one_request(
    hass: HomeAssistant, api: FakeApi
) -> None:
    api.next_status = 401
    coordinator = SunsetPredictorCoordinator(
        hass,
        SunsetPredictorApiClient(async_get_clientsession(hass), "revoked-key"),
        lat=48.8566,
        lon=2.3522,
        lang="en",
        scan_interval=120,
    )

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()

    assert api.types == ["next"]


async def test_server_error_makes_both_sensors_unavailable_until_it_recovers(
    hass: HomeAssistant,
    api: FakeApi,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    freezer.move_to("2026-12-30T10:00:00+00:00")
    await setup_integration(hass)

    api.next_status = 500
    await move_to(hass, freezer, "2026-12-30T12:00:00+00:00")
    assert hass.states.get(SUNSET_ENTITY).state == "unavailable"
    assert hass.states.get(NEXT_ENTITY).state == "unavailable"
    assert "Traceback" not in caplog.text

    api.next_status = 200
    await move_to(hass, freezer, "2026-12-30T14:00:00+00:00")
    assert hass.states.get(SUNSET_ENTITY).state == "72"
    assert hass.states.get(NEXT_ENTITY).state == "72"


# ---------- the refresh right after the API switches event ----------


async def test_switch_refresh_fires_31_minutes_after_the_event(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-30T15:00:00+00:00")  # the regular poll is due at 17:00
    await setup_integration(hass)
    api.calls.clear()
    api.next_event = sunrise_tomorrow()

    await move_to(hass, freezer, "2026-12-30T16:32:59+00:00")
    assert api.calls == []
    assert hass.states.get(NEXT_ENTITY).attributes["prediction_type"] == "sunset"

    await move_to(hass, freezer, SWITCH_AFTER_SUNSET)
    assert api.types == ["next"]
    assert hass.states.get(NEXT_ENTITY).attributes["prediction_type"] == "sunrise"


async def test_repeated_answers_leave_a_single_switch_refresh(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-30T12:00:00+00:00")
    await setup_integration(hass)
    await move_to(hass, freezer, "2026-12-30T14:00:00+00:00")
    await move_to(hass, freezer, "2026-12-30T16:00:00+00:00")
    assert api.types == ["next", "next", "next"]  # three answers for the same sunset
    api.calls.clear()

    await move_to(hass, freezer, SWITCH_AFTER_SUNSET)
    assert api.types == ["next"]


async def test_a_newer_answer_moves_the_switch_refresh(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-30T15:00:00+00:00")
    await setup_integration(hass, scan_interval=180)

    # The forecast now puts the sunset six minutes later.
    api.next_event = prediction(sunsetTime="2026-12-30T16:08:00.000Z")
    await coordinator_of(hass).async_refresh()
    await hass.async_block_till_done()
    api.calls.clear()

    await move_to(hass, freezer, SWITCH_AFTER_SUNSET)
    assert api.calls == []

    await move_to(hass, freezer, "2026-12-30T16:39:00+00:00")
    assert api.types == ["next"]


async def test_no_switch_refresh_for_an_event_that_is_over(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    # 40 minutes after the sunset the API should already answer with the
    # sunrise. If it still sends the sunset, do not refresh in a loop.
    freezer.move_to("2026-12-30T16:42:00+00:00")
    await setup_integration(hass)
    api.calls.clear()

    await move_to(hass, freezer, "2026-12-30T18:41:00+00:00")
    assert api.calls == []


async def test_unloading_cancels_the_switch_refresh(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-30T15:00:00+00:00")
    entry = await setup_integration(hass)
    coordinator = coordinator_of(hass)
    assert coordinator._unsub_switch_refresh is not None
    api.calls.clear()

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    # The timer itself is gone, not only ignored when it fires.
    assert coordinator._unsub_switch_refresh is None
    await move_to(hass, freezer, "2026-12-30T23:00:00+00:00")
    assert api.calls == []
    assert DOMAIN not in hass.data


async def test_switch_refresh_time_is_the_event_plus_31_minutes(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    # At night the upcoming event is tomorrow's sunrise.
    freezer.move_to(EVENING)
    api.next_event = sunrise_tomorrow()
    await setup_integration(hass, scan_interval=180)
    api.calls.clear()
    api.next_event = prediction(
        targetDate="2026-12-31", sunsetTime="2026-12-31T16:03:00.000Z", score=81
    )

    # Regular polls run every three hours from 20:00: 23:00, 02:00, 05:00, 08:00.
    # The switch refresh comes in between, at 07:44 + 31 minutes.
    await move_to(hass, freezer, "2026-12-30T23:00:00+00:00")
    await move_to(hass, freezer, "2026-12-31T02:00:00+00:00")
    await move_to(hass, freezer, "2026-12-31T05:00:00+00:00")
    assert len(api.calls) == 3
    api.next_event = prediction(
        targetDate="2026-12-31", sunsetTime="2026-12-31T16:03:00.000Z", score=83
    )

    await move_to(hass, freezer, "2026-12-31T07:59:00+00:00")
    assert len(api.calls) == 3

    expected = datetime.fromisoformat("2026-12-31T07:44:00+00:00") + timedelta(
        minutes=31
    )
    await move_to(hass, freezer, expected.isoformat())
    assert len(api.calls) == 4
    # Morning: the sunset sensor moves on to today's sunset.
    assert hass.states.get(SUNSET_ENTITY).state == "83"
    assert hass.states.get(SUNSET_ENTITY).attributes["target_date"] == "2026-12-31"
