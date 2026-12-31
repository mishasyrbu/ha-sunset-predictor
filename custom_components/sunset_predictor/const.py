"""Constants for the Sunset Predictor integration."""

DOMAIN = "sunset_predictor"
DEFAULT_SCAN_INTERVAL = 120  # minutes (2 hours)
MIN_SCAN_INTERVAL = 30  # minutes
MAX_SCAN_INTERVAL = 180  # minutes (3 hours)
DEFAULT_LANGUAGE = "en"
SUPPORTED_LANGUAGES = {
    "en": "English",
    "ru": "Русский",
    "fr": "Français",
    "ro": "Română",
    "uk": "Українська",
    "de": "Deutsch",
    "es": "Español",
    "it": "Italiano",
    "ar": "العربية",
    "ja": "日本語",
    "he": "עברית",
    "zh-CN": "中文 (简体)",
    "pt": "Português",
    "hi": "हिन्दी",
    "tr": "Türkçe",
    "id": "Bahasa Indonesia",
    "ko": "한국어",
    "vi": "Tiếng Việt",
    "pl": "Polski",
    "zh-TW": "中文 (繁體)",
    "th": "ไทย",
    "fa": "فارسی",
    "bn": "বাংলা",
}

API_BASE_URL = "https://sunset-predictor.com/api"
API_PREDICT_ENDPOINT = f"{API_BASE_URL}/predict/"

# `type` value that makes the API pick the upcoming event (sunrise or sunset).
EVENT_NEXT = "next"
PREDICTION_TYPE_SUNRISE = "sunrise"
PREDICTION_TYPE_SUNSET = "sunset"
