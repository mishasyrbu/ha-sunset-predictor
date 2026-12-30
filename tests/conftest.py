"""Shared fixtures: a fake sunset-predictor.com API behind the real client."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.sunset_predictor.const import API_PREDICT_ENDPOINT, DOMAIN

SUNSET_ENTITY = "sensor.sunset_predictor_sunset_prediction"
NEXT_ENTITY = "sensor.sunset_predictor_next_sun_event"

# Paris, 30 December 2026 (UTC).
SUNRISE_TODAY = "2026-12-30T07:44:00.000Z"
SUNSET_TODAY = "2026-12-30T16:02:00.000Z"
SUNRISE_TOMORROW = "2026-12-31T07:44:00.000Z"
SUNSET_TOMORROW = "2026-12-31T16:03:00.000Z"


def prediction(kind: str = "sunset", **overrides: Any) -> dict[str, Any]:
    """Return an API answer for a sunset or a sunrise."""
    data: dict[str, Any] = {
        "score": 72,
        "label": "High",
        "explanation": "Mid-level clouds should catch the light.",
        "confidence": "high",
        "predictionType": kind,
        "location": "Paris, FR",
        "sunsetTime": SUNSET_TODAY,
        "sunriseTime": SUNRISE_TODAY,
        "timezone": "Europe/Paris",
        "targetDate": "2026-12-30",
        "rawFactors": {
            "cloudCover": 45,
            "humidity": 60,
            "visibility": 10000,
            "windSpeed": 3.2,
            "windDegree": 240,
            "rainProb": 0.03,
            "condition": "Clouds",
            "temperature": 6.4,
            "dewPoint": 1.2,
            "pressure": 1018,
            "aqi": 2,
        },
    }
    data.update(overrides)
    return data


def sunrise_tomorrow(**overrides: Any) -> dict[str, Any]:
    """Return what `type=next` answers after today's sunset."""
    return prediction(
        "sunrise",
        score=55,
        label="Moderate",
        targetDate="2026-12-31",
        sunriseTime=SUNRISE_TOMORROW,
        sunsetTime=SUNSET_TOMORROW,
        **overrides,
    )


class FakeApi:
    """Answers GET /api/predict/ and records each request's query string."""

    def __init__(self, aioclient_mock: AiohttpClientMocker) -> None:
        self.next_event: dict[str, Any] = prediction()
        self.next_status = 200
        self.sunset: dict[str, Any] = prediction()
        self.sunset_status = 200
        self.calls: list[dict[str, str]] = []
        self._mock = aioclient_mock
        aioclient_mock.get(API_PREDICT_ENDPOINT, side_effect=self._respond)

    async def _respond(
        self, method: str, url: Any, _data: Any
    ) -> AiohttpClientMockResponse:
        query = dict(url.query)
        self.calls.append(query)
        if "type" in query:
            status, body = self.next_status, self.next_event
        else:
            status, body = self.sunset_status, self.sunset
        if status != 200:
            body = {"error": "refused", "code": "refused"}
        return AiohttpClientMockResponse(method, url, status=status, json=body)

    @property
    def types(self) -> list[str | None]:
        """The `type` of each request so far (None for a plain request)."""
        return [call.get("type") for call in self.calls]

    @property
    def request_headers(self) -> list[dict[str, str]]:
        """The headers of each request so far."""
        return [dict(call[3]) for call in self._mock.mock_calls]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from custom_components/."""


@pytest.fixture
def api(aioclient_mock: AiohttpClientMocker) -> FakeApi:
    """Return the fake API. Tests change its answers and read its calls."""
    return FakeApi(aioclient_mock)


async def setup_integration(
    hass: HomeAssistant, scan_interval: int = 120
) -> MockConfigEntry:
    """Add a config entry for Paris and set it up."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Sunset Predictor",
        unique_id="48.8566_2.3522",
        data={
            "api_key": "test-key",
            "latitude": 48.8566,
            "longitude": 2.3522,
            "language": "en",
            "scan_interval": scan_interval,
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
