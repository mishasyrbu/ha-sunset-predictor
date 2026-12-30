"""DataUpdateCoordinator for Sunset Predictor."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import aiohttp
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    SunsetPredictorApiClient,
    SunsetPredictorApiError,
    SunsetPredictorAuthError,
    SunsetPredictorEventUnavailableError,
)
from .const import DOMAIN, EVENT_NEXT, PREDICTION_TYPE_SUNRISE

_LOGGER = logging.getLogger(__name__)

# The API moves on to the next event 30 minutes after a sunrise or sunset.
# Refresh one minute later so the "Next sun event" sensor follows without
# waiting for the regular poll.
SWITCH_REFRESH_DELAY = timedelta(minutes=31)

# After the API refuses `type=next`, ask again only after this long. Until then
# each poll is a single plain request, as before version 1.3.0.
NEXT_EVENT_RETRY_AFTER = timedelta(hours=6)


@dataclass(slots=True)
class SunsetPredictorData:
    """The latest predictions, one per sensor."""

    # Latest sunset prediction. Kept through the night, while the API's
    # upcoming event is a sunrise.
    sunset: dict[str, Any] | None = None
    # Prediction for the upcoming event. None when the API refused `type=next`.
    next_event: dict[str, Any] | None = None


def is_sunrise(prediction: dict[str, Any] | None) -> bool:
    """Return True if the prediction scores a sunrise."""
    return (
        prediction is not None
        and prediction.get("predictionType") == PREDICTION_TYPE_SUNRISE
    )


def event_time(prediction: dict[str, Any] | None) -> str | None:
    """Return the ISO time of the event the prediction scores."""
    if prediction is None:
        return None
    key = "sunriseTime" if is_sunrise(prediction) else "sunsetTime"
    return prediction.get(key)


def route_sunset(
    next_event: dict[str, Any] | None, previous_sunset: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Return the value for the sunset sensor after a `type=next` answer.

    A sunset answer replaces it. A sunrise answer (or none) leaves the last
    sunset prediction in place.
    """
    if next_event is not None and not is_sunrise(next_event):
        return next_event
    return previous_sunset


class SunsetPredictorCoordinator(DataUpdateCoordinator[SunsetPredictorData]):
    """Coordinator to fetch sunset and sunrise prediction data."""

    def __init__(
        self,
        hass: HomeAssistant,
        api_client: SunsetPredictorApiClient,
        lat: float,
        lon: float,
        lang: str,
        scan_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=scan_interval),
        )
        self.api_client = api_client
        self.lat = lat
        self.lon = lon
        self.lang = lang
        self._unsub_switch_refresh: CALLBACK_TYPE | None = None
        self._next_event_retry_at: datetime | None = None
        self._next_event_refusal_logged = False

    async def _async_update_data(self) -> SunsetPredictorData:
        """Fetch the upcoming event and keep the sunset prediction up to date."""
        previous_sunset = self.data.sunset if self.data is not None else None
        try:
            next_event = await self._async_fetch_next_event()
            sunset = route_sunset(next_event, previous_sunset)
            if sunset is None or next_event is None:
                # No sunset prediction yet (first start at night), or the API
                # does not answer `type=next`: ask for the sunset directly.
                sunset = await self.api_client.async_get_prediction(
                    self.lat, self.lon, self.lang
                )
        except SunsetPredictorAuthError as err:
            raise ConfigEntryAuthFailed from err
        except SunsetPredictorApiError as err:
            raise UpdateFailed(str(err)) from err
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise UpdateFailed(f"Connection error: {err}") from err

        self._schedule_switch_refresh(next_event)
        return SunsetPredictorData(sunset=sunset, next_event=next_event)

    async def _async_fetch_next_event(self) -> dict[str, Any] | None:
        """Fetch the upcoming event. Return None while the API refuses it."""
        now = dt_util.utcnow()
        if self._next_event_retry_at is not None:
            if now < self._next_event_retry_at:
                return None
            self._next_event_retry_at = None

        try:
            next_event = await self.api_client.async_get_prediction(
                self.lat, self.lon, self.lang, EVENT_NEXT
            )
        except SunsetPredictorEventUnavailableError as err:
            self._next_event_retry_at = now + NEXT_EVENT_RETRY_AFTER
            # Warn once; later refusals only show up in the debug log.
            log = _LOGGER.debug if self._next_event_refusal_logged else _LOGGER.warning
            log(
                "The next sun event is unavailable (%s). The sunset prediction "
                "keeps updating; trying the next event again in %s hours",
                err,
                int(NEXT_EVENT_RETRY_AFTER.total_seconds() // 3600),
            )
            self._next_event_refusal_logged = True
            return None

        self._next_event_refusal_logged = False
        return next_event

    def _schedule_switch_refresh(self, next_event: dict[str, Any] | None) -> None:
        """Refresh once, right after the API moves on to the following event."""
        self.async_cancel_switch_refresh()
        event_at = dt_util.parse_datetime(event_time(next_event) or "")
        if event_at is None:
            return
        switch_at = dt_util.as_utc(event_at) + SWITCH_REFRESH_DELAY
        if switch_at <= dt_util.utcnow():
            return
        self._unsub_switch_refresh = async_track_point_in_utc_time(
            self.hass, self._async_switch_refresh, switch_at
        )

    async def _async_switch_refresh(self, _now: datetime) -> None:
        """Fetch the event that follows the one that just ended."""
        self._unsub_switch_refresh = None
        await self.async_request_refresh()

    @callback
    def async_cancel_switch_refresh(self) -> None:
        """Cancel the pending switch refresh, if any."""
        if self._unsub_switch_refresh is not None:
            self._unsub_switch_refresh()
            self._unsub_switch_refresh = None
