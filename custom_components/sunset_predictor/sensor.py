"""Sensor platform for Sunset Predictor."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, PREDICTION_TYPE_SUNSET
from .coordinator import SunsetPredictorCoordinator, event_time, is_sunrise


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sunset Predictor sensors from a config entry."""
    coordinator: SunsetPredictorCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            SunsetPredictionSensor(coordinator, entry),
            NextSunEventSensor(coordinator, entry),
        ]
    )


def prediction_attributes(data: dict[str, Any] | None) -> dict[str, Any]:
    """Return the state attributes for one prediction."""
    if data is None:
        return {}

    raw = data.get("rawFactors") or {}
    return {
        # Prediction
        "label": data.get("label"),
        "explanation": data.get("explanation"),
        "confidence": data.get("confidence"),
        "target_date": data.get("targetDate"),
        # Which event is scored, and when it happens (ISO 8601 UTC)
        "prediction_type": data.get("predictionType") or PREDICTION_TYPE_SUNSET,
        "event_time": event_time(data),
        # Times (ISO 8601 UTC)
        "sunset_time": data.get("sunsetTime"),
        "sunrise_time": data.get("sunriseTime"),
        "timezone": data.get("timezone"),
        # Location
        "location": data.get("location"),
        # Raw weather data
        "cloud_cover": raw.get("cloudCover"),
        "humidity": raw.get("humidity"),
        "visibility": raw.get("visibility"),
        "wind_speed": raw.get("windSpeed"),
        "wind_degree": raw.get("windDegree"),
        "rain_probability": raw.get("rainProb"),
        "condition": raw.get("condition"),
        "temperature": raw.get("temperature"),
        "dew_point": raw.get("dewPoint"),
        "pressure": raw.get("pressure"),
        "aqi": raw.get("aqi"),
    }


class SunsetPredictorSensor(
    CoordinatorEntity[SunsetPredictorCoordinator], SensorEntity
):
    """Base class: a prediction score with the prediction details as attributes."""

    _attr_native_unit_of_measurement = "score"
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SunsetPredictorCoordinator,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Sunset Predictor",
            manufacturer="sunset-predictor.com",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _prediction(self) -> dict[str, Any] | None:
        """Return the prediction this sensor shows."""
        raise NotImplementedError

    @property
    def native_value(self) -> int | None:
        """Return the prediction score."""
        prediction = self._prediction
        if prediction is None:
            return None
        return prediction.get("score")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional prediction data as attributes."""
        return prediction_attributes(self._prediction)


class SunsetPredictionSensor(SunsetPredictorSensor):
    """Sensor for the sunset prediction score."""

    _attr_icon = "mdi:weather-sunset"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_name = "Sunset Prediction"

    def __init__(
        self,
        coordinator: SunsetPredictorCoordinator,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_prediction"

    @property
    def _prediction(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        return data.sunset if data is not None else None


class NextSunEventSensor(SunsetPredictorSensor):
    """Sensor for the upcoming event: the sunset, then the next sunrise.

    No state class: the value switches between sunset and sunrise scores, so
    long-term statistics over it would mix the two.
    """

    _attr_translation_key = "next_sun_event"

    def __init__(
        self,
        coordinator: SunsetPredictorCoordinator,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_next"

    @property
    def _prediction(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        return data.next_event if data is not None else None

    @property
    def available(self) -> bool:
        """Unavailable while the API does not answer for the upcoming event."""
        return super().available and self._prediction is not None

    @property
    def icon(self) -> str:
        """Follow the event: sunrise or sunset."""
        if is_sunrise(self._prediction):
            return "mdi:weather-sunset-up"
        return "mdi:weather-sunset-down"
