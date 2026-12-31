"""The Configure (options) form."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import FakeApi, setup_integration

PARIS = {"latitude": 48.8566, "longitude": 2.3522}
BERLIN = {"latitude": 52.52, "longitude": 13.405}


async def test_options_form_opens_with_the_current_values(
    hass: HomeAssistant, api: FakeApi
) -> None:
    entry = await setup_integration(hass, scan_interval=60)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    defaults = {str(key): key.default() for key in result["data_schema"].schema}
    assert defaults == {"language": "en", "scan_interval": 60, **PARIS}


async def test_saving_the_options_form_reloads_with_the_new_values(
    hass: HomeAssistant, api: FakeApi
) -> None:
    entry = await setup_integration(hass)
    api.calls.clear()
    new_options = {"language": "de", "scan_interval": 30, **PARIS}

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], new_options
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == new_options
    # Same place, so the key is not checked again: the only request is the reloaded
    # integration's first one, in the new language.
    assert [(call["lang"], call.get("type")) for call in api.calls] == [("de", "next")]


async def test_moving_the_location_checks_the_key_there_first(
    hass: HomeAssistant, api: FakeApi
) -> None:
    entry = await setup_integration(hass)
    api.calls.clear()
    api.sunset_status = 401  # the key check is a request without `type`

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"language": "en", "scan_interval": 120, **BERLIN}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
    assert entry.options == {}
    assert [(call["lat"], call["lon"]) for call in api.calls] == [("52.52", "13.405")]
