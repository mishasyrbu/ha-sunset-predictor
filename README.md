# HA Sunset Predictor

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

A Home Assistant integration that predicts sunset and sunrise quality using [sunset-predictor.com](https://sunset-predictor.com).

| Full | Compact and tile |
|:---:|:---:|
| ![Full layout](images/card-full-dark.png) | ![Compact and tile layouts](images/card-compact-tile-dark.png) |

*Screenshots from the companion [sunset-predictor-card](https://github.com/mishasyrbu/sunset-predictor-card)*

## Features

- Sunset quality score (0–100) based on weather conditions
- "Next sun event" sensor: the sunset score during the day, the next sunrise score once the sunset is over
- Detailed weather factors (cloud cover, humidity, visibility, wind, rain)
- Sunset and sunrise times
- Explanations in 23 languages (en, ru, fr, ro, uk, de, es, it, ar, ja, he, zh-CN, pt, hi, tr, id, ko, vi, pl, zh-TW, th, fa, bn)
- Configurable polling interval (30 minutes to 3 hours)

## Requirements

- Home Assistant 2024.1 or newer
- An API key from [sunset-predictor.com](https://sunset-predictor.com/dashboard/api-keys/). The free plan is enough: see [API requests](#api-requests).
- Optional, for the dashboard: the companion [sunset-predictor-card](https://github.com/mishasyrbu/sunset-predictor-card). Showing the sunrise needs card 2.1.0 or newer.

## Installation

### HACS (Recommended)

1. Open HACS in Home Assistant
2. Click the three dots menu → **Custom repositories**
3. Add this repository URL and select **Integration** as the category
4. Search for "Sunset Predictor" and install
5. Restart Home Assistant

### Manual

1. Copy the `custom_components/sunset_predictor` folder to your Home Assistant `config/custom_components/` directory
2. Restart Home Assistant

## Configuration

1. Create an API key on [sunset-predictor.com/dashboard/api-keys](https://sunset-predictor.com/dashboard/api-keys/) (you need an account with a verified email)
2. Go to **Settings → Devices & Services → Add Integration**
3. Search for "Sunset Predictor"
4. Fill in the form:

| Field | Default | Notes |
|-------|---------|-------|
| API Key | | The key from step 1 |
| Latitude, Longitude | Your Home Assistant location | The place the prediction is for |
| Language | English | The language of the `explanation` attribute |
| Polling interval (minutes) | 120 | 30 to 180. See [API requests](#api-requests) |

To change the location, language or polling interval later, go to **Settings → Devices & Services → Sunset Predictor → Configure**.

The API key cannot be changed there. If your key stops working (expired or revoked), both sensors become unavailable and the Home Assistant log reports an invalid API key. To use a new key, remove the integration and add it again. The sensors come back with their default entity ids, so an entity you renamed has to be renamed again.

To follow a second location, add the integration again with other coordinates. Its sensors get `_2` at the end of their entity ids.

## Sensors

The integration creates two sensors for each configured location. The entity ids below are the ones Home Assistant gives a new install on an English system; yours may differ if you renamed them or installed an early version.

| Sensor | Entity id | State |
|--------|-----------|-------|
| Sunset Prediction | `sensor.sunset_predictor_sunset_prediction` | Quality score (0–100) of today's sunset. Always a sunset score: overnight it keeps the last one, and it moves on to the new day's sunset about 30 minutes after sunrise. |
| Next sun event | `sensor.sunset_predictor_next_sun_event` | Quality score (0–100) of the upcoming event. It shows the sunset until 30 minutes after it, then the next sunrise until 30 minutes after that, and so on. |

Use **Sunset Prediction** in automations that are about the sunset ("notify me when tonight's sunset scores above 70"). Use **Next sun event** on a dashboard that should show the sunrise forecast once the sunset is over; the [companion card](https://github.com/mishasyrbu/sunset-predictor-card), version 2.1.0 or newer, reads its `prediction_type` attribute. An older card ignores that attribute and labels the sunrise score as a sunset.

Both sensors have the same attributes:

| Attribute | Meaning |
|-----------|---------|
| `prediction_type` | `sunset` or `sunrise`: the event the score is for (always `sunset` on the Sunset Prediction sensor) |
| `event_time` | When that event happens (ISO 8601, UTC) |
| `label`, `explanation`, `confidence` | The prediction in words |
| `target_date` | The local date of the scored event |
| `sunset_time`, `sunrise_time`, `timezone`, `location` | Sun times of that date (ISO 8601, UTC) and the place |
| `cloud_cover`, `humidity`, `visibility`, `wind_speed`, `wind_degree`, `rain_probability`, `condition`, `temperature`, `dew_point`, `pressure`, `aqi` | Weather the score is based on |

The Next sun event sensor is unavailable when the API cannot give an upcoming event (for example at a location in polar day or polar night). The Sunset Prediction sensor is not affected by that.

### API requests

The integration makes one request per polling interval, day and night, plus one right after each switch between sunset and sunrise so the sensor follows on time. At the default 2-hour interval that is about 14 requests a day for each configured location; at the 30-minute minimum about 50, at the 3-hour maximum about 10. The free plan allows 100 a day. (Before version 1.3.0 the integration made no requests at night.)

## Development

### Prerequisites

- Python 3.13
- A running Home Assistant instance (or [dev container](https://developers.home-assistant.io/docs/development_environment))

### Setup

```bash
git clone https://github.com/mishasyrbu/ha-sunset-predictor.git
cd ha-sunset-predictor
python -m venv venv
source venv/bin/activate
pip install -r requirements_test.txt   # Home Assistant and the test tools
```

### Project structure

```
custom_components/sunset_predictor/
├── __init__.py       # Integration setup and teardown
├── api.py            # API client for sunset-predictor.com
├── config_flow.py    # Config and options flow UI
├── const.py          # Constants (domain, defaults, endpoints)
├── coordinator.py    # DataUpdateCoordinator: one request per poll, routed to both sensors
├── sensor.py         # The two sensors exposing score and attributes
├── manifest.json
├── strings.json
└── translations/     # Localized strings, one file per language of the API (zh-CN is zh-Hans, zh-TW is zh-Hant)
tests/                # Unit tests (pytest, Home Assistant test harness)
```

### Testing

#### Unit tests

```bash
pytest
```

The tests run the integration inside Home Assistant's test harness against a fake API: which requests are made, how answers reach the two sensors, and when the refresh after a sunset or sunrise fires. They also check that every language in `const.py` has a complete translation file and is accepted by the setup and options forms.

#### CI validation

The repository runs three checks on every push and PR:

- **Unit tests** — the `pytest` suite above
- **HACS validation** — ensures the integration meets [HACS](https://hacs.xyz/) requirements
- **hassfest** — validates `manifest.json` and integration structure against Home Assistant standards

#### Manual testing

1. Copy `custom_components/sunset_predictor` into your HA `config/custom_components/` directory:
   ```bash
   scp -r custom_components/sunset_predictor user@your-ha-server:/path/to/homeassistant/config/custom_components/sunset_predictor
   ```
2. Restart Home Assistant
3. Add the integration via **Settings → Devices & Services → Add Integration**
4. Verify both sensor entities appear and report a score
5. Test the options flow by changing language, polling interval, or coordinates

#### Key scenarios to verify

- **Setup flow**: valid API key creates the entry; invalid key shows an error
- **Duplicate prevention**: adding the same coordinates twice is rejected
- **Options flow**: changing settings reloads the integration with updated values
- **Switch to sunrise**: about 31 minutes after sunset, Next sun event changes to the sunrise score (`prediction_type: sunrise`) while Sunset Prediction keeps the sunset score
- **Switch back**: about 31 minutes after sunrise, both sensors show the new day's sunset
- **Auth failure**: with an expired/revoked API key both sensors become unavailable and the log reports an invalid API key. There is no re-authentication form: a new key needs the integration removed and added again
- **Network errors**: temporary API outages show as "unavailable" without crashing the integration

## Companion Card

For a beautiful dashboard display, use the companion Lovelace card: [sunset-predictor-card](https://github.com/mishasyrbu/sunset-predictor-card). Use version 2.1.0 or newer with the Next sun event sensor.

## Support

If you find this integration useful, consider buying me a coffee ☕

[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-support-yellow?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/mishasyrbu)
