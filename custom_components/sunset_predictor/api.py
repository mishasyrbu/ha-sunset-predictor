"""API client for Sunset Predictor."""

from __future__ import annotations

import logging

import aiohttp

from .const import API_PREDICT_ENDPOINT

_LOGGER = logging.getLogger(__name__)


class SunsetPredictorApiError(Exception):
    """Base exception for API errors."""


class SunsetPredictorAuthError(SunsetPredictorApiError):
    """Authentication error."""


class SunsetPredictorEventUnavailableError(SunsetPredictorApiError):
    """The API refused the requested event (`type`), not the request as a whole."""


# Answers to a request with `type` that say "not this event": unknown type (400),
# sunrise predictions switched off on the server (404), no such event at this
# location on that day (422).
_EVENT_REFUSED_STATUSES = (400, 404, 422)


class SunsetPredictorApiClient:
    """Client for the Sunset Predictor API."""

    def __init__(self, session: aiohttp.ClientSession, api_key: str) -> None:
        self._session = session
        self._api_key = api_key

    async def async_get_prediction(
        self, lat: float, lon: float, lang: str, event: str | None = None
    ) -> dict:
        """Fetch a prediction from the API.

        Without `event` the API scores today's sunset. `event="next"` makes it
        pick the upcoming event: the sunset until 30 minutes after it, then the
        next sunrise (and the other way round in the morning).
        """
        headers = {"x-api-key": self._api_key}
        params = {"lat": str(lat), "lon": str(lon), "lang": lang}
        if event is not None:
            params["type"] = event

        try:
            async with self._session.get(
                API_PREDICT_ENDPOINT,
                headers=headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status == 401:
                    raise SunsetPredictorAuthError("Invalid API key")
                if resp.status == 429:
                    raise SunsetPredictorApiError("API rate limit exceeded")
                if event is not None and resp.status in _EVENT_REFUSED_STATUSES:
                    raise SunsetPredictorEventUnavailableError(
                        f"API refused type={event} with HTTP {resp.status}"
                    )
                resp.raise_for_status()
                return await resp.json()
        except (SunsetPredictorAuthError, SunsetPredictorApiError):
            raise
        except aiohttp.ClientError as err:
            raise SunsetPredictorApiError(
                f"Error communicating with API: {err}"
            ) from err

    async def async_validate_key(self, lat: float, lon: float) -> str | None:
        """Test API key validity. Returns None on success, or an error key string."""
        try:
            await self.async_get_prediction(lat, lon, "en")
            return None
        except SunsetPredictorAuthError:
            return "invalid_auth"
        except SunsetPredictorApiError:
            return "cannot_connect"
