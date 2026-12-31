"""The language list, the translation files and the forms stay in step."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator

import pytest
import voluptuous as vol
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.sunset_predictor.const import (
    DEFAULT_LANGUAGE,
    DOMAIN,
    SUPPORTED_LANGUAGES,
)

from .conftest import FakeApi, setup_integration

COMPONENT = Path(__file__).parent.parent / "custom_components" / "sunset_predictor"
TRANSLATIONS = COMPONENT / "translations"
BRAND = "Sunset Predictor"

# The `lang` values of sunset-predictor.com's API (the site's own language list).
API_LANGUAGES = {
    "en", "ru", "fr", "ro", "uk", "de", "es", "it", "ar", "ja", "he", "zh-CN", "pt", "hi",
    "tr", "id", "ko", "vi", "pl", "zh-TW", "th", "fa", "bn",
}  # fmt: skip

# Added in 1.4.0.
NEW_LANGUAGES = ["tr", "id", "ko", "vi", "pl", "zh-TW", "th", "fa", "bn"]

# The API names the two Chinese variants by region, Home Assistant by script.
HA_LANGUAGE = {"zh-CN": "zh-Hans", "zh-TW": "zh-Hant"}

FORM_INPUT = {
    "api_key": "test-key",
    "latitude": 48.8566,
    "longitude": 2.3522,
    "scan_interval": 120,
}


def flatten(node: dict[str, Any], prefix: str = "") -> Iterator[tuple[str, str]]:
    """Yield ("config.step.user.title", "Sunset Predictor") for every string."""
    for key, value in node.items():
        if isinstance(value, dict):
            yield from flatten(value, f"{prefix}{key}.")
        else:
            yield f"{prefix}{key}", value


def load(path: Path) -> dict[str, str]:
    return dict(flatten(json.loads(path.read_text(encoding="utf-8"))))


STRINGS = load(COMPONENT / "strings.json")
TRANSLATION_FILES = sorted(TRANSLATIONS.glob("*.json"))


def test_offers_every_language_of_the_api() -> None:
    assert set(SUPPORTED_LANGUAGES) == API_LANGUAGES
    assert DEFAULT_LANGUAGE in SUPPORTED_LANGUAGES


def test_language_names_are_filled_in_and_distinct() -> None:
    names = list(SUPPORTED_LANGUAGES.values())
    assert all(name.strip() for name in names)
    assert len(set(names)) == len(names)


def test_every_offered_language_has_a_translation_file_and_no_other() -> None:
    expected = {HA_LANGUAGE.get(code, code) for code in SUPPORTED_LANGUAGES}
    assert {path.stem for path in TRANSLATION_FILES} == expected


def test_english_translation_is_strings_json() -> None:
    assert load(TRANSLATIONS / "en.json") == STRINGS


@pytest.mark.parametrize("path", TRANSLATION_FILES, ids=lambda path: path.stem)
def test_translation_file_is_complete(path: Path) -> None:
    translated = load(path)

    # Same keys in the same order: nothing missing, nothing left over.
    assert list(translated) == list(STRINGS)
    assert all(value.strip() for value in translated.values())

    # The product name is not translated.
    for key, english in STRINGS.items():
        if BRAND in english:
            assert BRAND in translated[key], key


@pytest.mark.parametrize("path", TRANSLATION_FILES, ids=lambda path: path.stem)
def test_translation_file_is_actually_translated(path: Path) -> None:
    if path.stem == "en":
        return
    translated = load(path)
    # A single word can be the same in two languages ("Latitude" in French). A phrase
    # cannot, except the product name on its own.
    same = [
        key
        for key, english in STRINGS.items()
        if translated[key] == english and " " in english and english != BRAND
    ]
    assert same == []


@pytest.mark.parametrize("language", NEW_LANGUAGES)
async def test_setup_form_takes_a_new_language_and_asks_the_api_in_it(
    hass: HomeAssistant, api: FakeApi, language: str
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**FORM_INPUT, "language": language}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["language"] == language
    # The key check asks in English; the sensors' first request uses the chosen language.
    assert [call["lang"] for call in api.calls] == ["en", language]


async def test_setup_form_refuses_a_language_the_api_does_not_have(
    hass: HomeAssistant, api: FakeApi
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    with pytest.raises(vol.Invalid):
        await hass.config_entries.flow.async_configure(
            result["flow_id"], {**FORM_INPUT, "language": "xx"}
        )

    assert api.calls == []


async def test_options_form_takes_a_new_language_and_asks_the_api_in_it(
    hass: HomeAssistant, api: FakeApi
) -> None:
    entry = await setup_integration(hass)
    api.calls.clear()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"language": "ko", "scan_interval": 120, "latitude": 48.8566, "longitude": 2.3522},
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert api.calls and all(call["lang"] == "ko" for call in api.calls)
