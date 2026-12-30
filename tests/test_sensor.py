"""The two sensors: ids, state and attributes."""

from __future__ import annotations

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .conftest import (
    NEXT_ENTITY,
    SUNRISE_TODAY,
    SUNRISE_TOMORROW,
    SUNSET_ENTITY,
    SUNSET_TODAY,
    SUNSET_TOMORROW,
    FakeApi,
    prediction,
    setup_integration,
    sunrise_tomorrow,
)

# What the sunset sensor exposed before 1.3.0. Dashboards and automations read these.
ATTRIBUTES_BEFORE_1_3_0 = {
    "label": "High",
    "explanation": "Mid-level clouds should catch the light.",
    "confidence": "high",
    "target_date": "2026-12-30",
    "sunset_time": SUNSET_TODAY,
    "sunrise_time": SUNRISE_TODAY,
    "timezone": "Europe/Paris",
    "location": "Paris, FR",
    "cloud_cover": 45,
    "humidity": 60,
    "visibility": 10000,
    "wind_speed": 3.2,
    "wind_degree": 240,
    "rain_probability": 0.03,
    "condition": "Clouds",
    "temperature": 6.4,
    "dew_point": 1.2,
    "pressure": 1018,
    "aqi": 2,
}


async def test_entities_and_unique_ids(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-30T14:00:00+00:00")
    entry = await setup_integration(hass)

    registry = er.async_get(hass)
    entities = {
        item.entity_id: item.unique_id
        for item in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    assert entities == {
        SUNSET_ENTITY: f"{entry.entry_id}_prediction",
        NEXT_ENTITY: f"{entry.entry_id}_next",
    }
    assert hass.states.get(SUNSET_ENTITY).name == "Sunset Predictor Sunset Prediction"
    assert hass.states.get(NEXT_ENTITY).name == "Sunset Predictor Next sun event"


async def test_sunset_sensor_keeps_its_attributes_and_gains_two(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-30T14:00:00+00:00")
    await setup_integration(hass)

    state = hass.states.get(SUNSET_ENTITY)
    assert state.state == "72"
    for name, value in ATTRIBUTES_BEFORE_1_3_0.items():
        assert state.attributes[name] == value, name
    assert state.attributes["prediction_type"] == "sunset"
    assert state.attributes["event_time"] == SUNSET_TODAY
    assert state.attributes["unit_of_measurement"] == "score"
    assert state.attributes["state_class"] == "measurement"
    assert state.attributes["icon"] == "mdi:weather-sunset"


async def test_next_sensor_shows_the_sunset_before_sunset(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-30T14:00:00+00:00")
    await setup_integration(hass)

    state = hass.states.get(NEXT_ENTITY)
    assert state.state == "72"
    for name, value in ATTRIBUTES_BEFORE_1_3_0.items():
        assert state.attributes[name] == value, name
    assert state.attributes["prediction_type"] == "sunset"
    assert state.attributes["event_time"] == SUNSET_TODAY
    assert state.attributes["unit_of_measurement"] == "score"
    assert state.attributes["icon"] == "mdi:weather-sunset-down"
    # It mixes sunset and sunrise scores: no long-term statistics.
    assert "state_class" not in state.attributes


async def test_next_sensor_shows_the_sunrise_after_sunset(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-30T20:00:00+00:00")
    api.next_event = sunrise_tomorrow()
    await setup_integration(hass)

    state = hass.states.get(NEXT_ENTITY)
    assert state.state == "55"
    assert state.attributes["label"] == "Moderate"
    assert state.attributes["prediction_type"] == "sunrise"
    assert state.attributes["event_time"] == SUNRISE_TOMORROW
    # The times stay as the API sends them: those of the scored day.
    assert state.attributes["sunrise_time"] == SUNRISE_TOMORROW
    assert state.attributes["sunset_time"] == SUNSET_TOMORROW
    assert state.attributes["target_date"] == "2026-12-31"
    assert state.attributes["icon"] == "mdi:weather-sunset-up"


async def test_answer_without_prediction_type_counts_as_a_sunset(
    hass: HomeAssistant, api: FakeApi, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-30T14:00:00+00:00")
    answer = prediction()
    del answer["predictionType"]
    api.next_event = answer
    await setup_integration(hass)

    assert api.types == ["next"]
    for entity_id in (SUNSET_ENTITY, NEXT_ENTITY):
        state = hass.states.get(entity_id)
        assert state.state == "72"
        assert state.attributes["prediction_type"] == "sunset"
        assert state.attributes["event_time"] == SUNSET_TODAY
