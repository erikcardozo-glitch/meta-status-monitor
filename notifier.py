"""
Envío de mensajes a Slack usando Incoming Webhooks + Block Kit.
"""

import logging
from datetime import datetime, timedelta

import pytz
import requests

import config

logger = logging.getLogger(__name__)


def _post(blocks: list, text: str = "") -> None:
    """Envía un mensaje al webhook de Slack."""
    payload = {"text": text, "blocks": blocks}
    try:
        resp = requests.post(config.SLACK_WEBHOOK_URL, json=payload, timeout=10)
        resp.raise_for_status()
        logger.info("Mensaje enviado a Slack OK")
    except requests.RequestException as exc:
        logger.error("Error enviando a Slack: %s", exc)
        raise


def _severity_line(severity: str, text: str) -> str:
    emoji = config.SEVERITY_EMOJI.get(severity, "❓")
    return f"{emoji} {text or severity.capitalize()}"


def _next_report_time() -> str:
    tz = pytz.timezone(config.TIMEZONE)
    now = datetime.now(tz)
    next_report = now.replace(
        hour=config.DAILY_REPORT_HOUR, minute=0, second=0, microsecond=0
    )
    if next_report <= now:
        next_report += timedelta(days=1)
    return next_report.strftime("%d/%m/%Y %H:%M %Z")


def send_daily_report(status: dict) -> None:
    """Reporte diario completo, siempre se envía."""
    severity = status["final_severity"]
    overall_text = status["overall_text"] or status["overall_status"].capitalize()
    checked_at = status["checked_at"]

    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": "📊 Reporte diario – Meta Ads Status",
                "emoji": True,
            },
        },
        {"type": "divider"},
        {
            "type": "section",
            "fields": [
                {
                    "type": "mrkdwn",
                    "text": f"*Estado general*\n{_severity_line(severity, overall_text)}",
                },
                {
                    "type": "mrkdwn",
                    "text": f"*Verificado*\n{checked_at}",
                },
            ],
        },
    ]

    # Componente específico de Meta Ads
    if status.get("meta_ads_component"):
        comp = status["meta_ads_component"]
        comp_emoji = config.SEVERITY_EMOJI.get(comp["severity"], "❓")
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Meta Ads / Facebook Ads*\n{comp_emoji} {comp['status']}",
            },
        })

    # Componentes con problemas
    issues = status.get("components_with_issues", [])
    if issues:
        lines = "\n".join(
            f"• {c['name']}: {config.SEVERITY_EMOJI.get(c['severity'], '❓')} {c['status']}"
            for c in issues
        )
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Componentes con problemas*\n{lines}",
            },
        })

    # Incidentes activos
    incidents = status.get("incidents", [])
    if incidents:
        lines = "\n".join(f"• {inc}" for inc in incidents)
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Incidentes activos*\n{lines}",
            },
        })

    # Si todo está bien y no hay nada más que reportar
    if severity == "none" and not issues and not incidents:
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": "✅ Todos los sistemas operan con normalidad.",
            },
        })

    # Footer
    blocks += [
        {"type": "divider"},
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": (
                        f"Fuente: <{config.META_STATUS_URL}|metastatus.com> · "
                        f"Próximo reporte: {_next_report_time()}"
                    ),
                }
            ],
        },
    ]

    _post(blocks, text="📊 Reporte diario – Meta Ads Status")


def send_alert(status: dict) -> None:
    """Alerta inmediata cuando se detecta un nuevo problema."""
    severity = status["final_severity"]
    overall_text = status["overall_text"] or severity.capitalize()
    checked_at = status["checked_at"]

    issues = status.get("components_with_issues", [])
    incidents = status.get("incidents", [])

    affected_lines = "\n".join(
        f"• {c['name']}: {config.SEVERITY_EMOJI.get(c['severity'], '❓')} {c['status']}"
        for c in issues
    )
    incident_lines = "\n".join(f"• {inc}" for inc in incidents)

    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": "🔴 Alerta Meta Ads – Problema detectado",
                "emoji": True,
            },
        },
        {"type": "divider"},
        {
            "type": "section",
            "fields": [
                {
                    "type": "mrkdwn",
                    "text": f"*Estado*\n{_severity_line(severity, overall_text)}",
                },
                {
                    "type": "mrkdwn",
                    "text": f"*Detectado*\n{checked_at}",
                },
            ],
        },
    ]

    if affected_lines:
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Componentes afectados*\n{affected_lines}",
            },
        })

    if incident_lines:
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Incidentes reportados*\n{incident_lines}",
            },
        })

    blocks += [
        {"type": "divider"},
        {
            "type": "actions",
            "elements": [
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "Ver estado completo"},
                    "url": config.META_STATUS_URL,
                    "style": "danger",
                }
            ],
        },
    ]

    _post(blocks, text="🔴 Alerta Meta Ads – Problema detectado")


def send_resolution(status: dict, previous_severity: str) -> None:
    """Notificación cuando un problema se resuelve."""
    checked_at = status["checked_at"]
    prev_emoji = config.SEVERITY_EMOJI.get(previous_severity, "❓")

    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": "✅ Resuelto – Meta Ads volvió a la normalidad",
                "emoji": True,
            },
        },
        {"type": "divider"},
        {
            "type": "section",
            "fields": [
                {
                    "type": "mrkdwn",
                    "text": f"*Estado anterior*\n{prev_emoji} {previous_severity.capitalize()}",
                },
                {
                    "type": "mrkdwn",
                    "text": "*Estado actual*\n✅ Operational",
                },
            ],
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"El problema ha sido resuelto. Verificado a las {checked_at}.",
            },
        },
        {"type": "divider"},
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": f"Fuente: <{config.META_STATUS_URL}|metastatus.com>",
                }
            ],
        },
    ]

    _post(blocks, text="✅ Resuelto – Meta Ads volvió a la normalidad")


def send_scraping_error(error_message: str) -> None:
    """Alerta cuando el scraping falla repetidamente."""
    tz = pytz.timezone(config.TIMEZONE)
    now = datetime.now(tz).isoformat()

    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": "⚠️ Meta Ads Monitor – Error de conexión",
                "emoji": True,
            },
        },
        {"type": "divider"},
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": (
                    f"*No se pudo obtener el estado de Meta Ads.*\n\n"
                    f"```{error_message}```\n\n"
                    f"Verificar manualmente: <{config.META_STATUS_URL}|metastatus.com>"
                ),
            },
        },
        {
            "type": "context",
            "elements": [
                {"type": "mrkdwn", "text": f"Hora del error: {now}"}
            ],
        },
    ]

    _post(blocks, text="⚠️ Meta Ads Monitor – Error de conexión")
