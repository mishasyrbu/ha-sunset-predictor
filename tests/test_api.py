"""The API client: what it sends, and how it reads refusals."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.sunset_predictor.api import (
    SunsetPredictorApiClient,
    SunsetPredictorApiError,
    SunsetPredictorAuthError,
    SunsetPredictorEventUnavailableError,
)

from .conftest import FakeApi, prediction


@pytest.fixture
def client(hass: HomeAssistant, api: FakeApi) -> SunsetPredictorApiClient:
    """Return the real client on a mocked HTTP session."""
    return SunsetPredictorApiClient(async_get_clientsession(hass), "test-key")


async def test_next_event_request_sends_type_next(
    client: SunsetPredictorApiClient, api: FakeApi
) -> None:
    api.next_event = prediction("sunrise")

    result = await client.async_get_prediction(48.8566, 2.3522, "fr", "next")

    assert result["predictionType"] == "sunrise"
    assert api.calls == [
        {"lat": "48.8566", "lon": "2.3522", "lang": "fr", "type": "next"}
    ]
    assert api.request_headers[0]["x-api-key"] == "test-key"


async def test_plain_request_sends_no_type(
    client: SunsetPredictorApiClient, api: FakeApi
) -> None:
    await client.async_get_prediction(48.8566, 2.3522, "en")

    assert api.calls == [{"lat": "48.8566", "lon": "2.3522", "lang": "en"}]


async def test_key_validation_is_a_plain_request(
    client: SunsetPredictorApiClient, api: FakeApi
) -> None:
    assert await client.async_validate_key(48.8566, 2.3522) is None
    assert api.types == [None]

    api.sunset_status = 401
    assert await client.async_validate_key(48.8566, 2.3522) == "invalid_auth"

    api.sunset_status = 500
    assert await client.async_validate_key(48.8566, 2.3522) == "cannot_connect"


@pytest.mark.parametrize("status", [400, 404, 422])
async def test_refused_event_is_reported_as_event_unavailable(
    client: SunsetPredictorApiClient, api: FakeApi, status: int
) -> None:
    api.next_status = status

    with pytest.raises(SunsetPredictorEventUnavailableError):
        await client.async_get_prediction(48.8566, 2.3522, "en", "next")


@pytest.mark.parametrize("status", [400, 404, 422, 500])
async def test_plain_request_errors_are_not_event_refusals(
    client: SunsetPredictorApiClient, api: FakeApi, status: int
) -> None:
    api.sunset_status = status

    with pytest.raises(SunsetPredictorApiError) as err:
        await client.async_get_prediction(48.8566, 2.3522, "en")

    assert not isinstance(err.value, SunsetPredictorEventUnavailableError)


async def test_auth_and_rate_limit_errors_win_over_event_refusal(
    client: SunsetPredictorApiClient, api: FakeApi
) -> None:
    api.next_status = 401
    with pytest.raises(SunsetPredictorAuthError):
        await client.async_get_prediction(48.8566, 2.3522, "en", "next")

    api.next_status = 429
    with pytest.raises(SunsetPredictorApiError) as err:
        await client.async_get_prediction(48.8566, 2.3522, "en", "next")
    assert not isinstance(err.value, SunsetPredictorEventUnavailableError)

    api.next_status = 500
    with pytest.raises(SunsetPredictorApiError) as err:
        await client.async_get_prediction(48.8566, 2.3522, "en", "next")
    assert not isinstance(err.value, SunsetPredictorEventUnavailableError)
