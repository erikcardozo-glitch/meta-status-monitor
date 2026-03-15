import os

SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL")
DAILY_REPORT_HOUR = int(os.getenv("DAILY_REPORT_HOUR", "9"))

TIMEZONE = "America/Argentina/Buenos_Aires"
META_STATUS_URL = "https://metastatus.com/"

MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 5

SEVERITY_EMOJI = {
    "none": "✅",
    "minor": "⚠️",
    "major": "🔴",
    "unknown": "❓",
}


def validate():
    if not SLACK_WEBHOOK_URL:
        raise EnvironmentError(
            "SLACK_WEBHOOK_URL no está configurada."
        )
