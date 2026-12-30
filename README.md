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
- Localized explanations (en, ru, fr, ro, uk, de, es, it, ar, ja, he, zh-CN, pt, hi)
- Configurable polling interval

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

1. Go to **Settings → Devices & Services → Add Integration**
2. Search for "Sunset Predictor"
3. Enter your API key from [sunset-predictor.com](https://sunset-predictor.com)
4. Configure your location and language

## Sensors

The integration creates two sensors for each configured location. The entity ids below are the ones Home Assistant gives a new install on an English system; yours may differ if you renamed them or installed an early version.

| Sensor | Entity id | State |
|--------|-----------|-------|
| Sunset Prediction | `sensor.sunset_predictor_sunset_prediction` | Quality score (0–100) of today's sunset. Always a sunset score: overnight it keeps the last one, and it moves on to the new day's sunset about 30 minutes after sunrise. |
| Next sun event | `sensor.sunset_predictor_next_sun_event` | Quality score (0–100) of the upcoming event. It shows the sunset until 30 minutes after it, then the next sunrise until 30 minutes after that, and so on. |

Use **Sunset Prediction** in automations that are about the sunset ("notify me when tonight's sunset scores above 70"). Use **Next sun event** on a dashboard that should show the sunrise forecast once the sunset is over; the [companion card](https://github.com/mishasyrbu/sunset-predictor-card) reads its `prediction_type` attribute.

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

The integration makes one request per polling interval, day and night, plus one right after each switch between sunset and sunrise so the sensor follows on time. At the default 2-hour interval that is about 14 requests a day for each configured location; at the 30-minute minimum about 50. The free plan allows 100 a day. (Before version 1.3.0 the integration made no requests at night.)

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
└── translations/     # Localized strings (en, ru, fr, ro, uk, de, es, it, ar, ja, he, zh-Hans, pt, hi)
tests/                # Unit tests (pytest, Home Assistant test harness)
```

### Testing

#### Unit tests

```bash
pytest
```

The tests run the integration inside Home Assistant's test harness against a fake API: which requests are made, how answers reach the two sensors, and when the refresh after a sunset or sunrise fires.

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
- **Auth failure**: an expired/revoked API key triggers HA's reauthentication flow
- **Network errors**: temporary API outages show as "unavailable" without crashing the integration

## Companion Card

For a beautiful dashboard display, use the companion Lovelace card: [sunset-predictor-card](https://github.com/mishasyrbu/sunset-predictor-card)

## Support

If you find this integration useful, consider buying me a coffee ☕

[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-support-yellow?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/mishasyrbu)
