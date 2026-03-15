"""
Obtiene el estado de Meta Ads desde la API JSON de metastatus.com.

Endpoints usados:
  https://metastatus.com/data/orgs.json          — estado de todos los servicios
  https://metastatus.com/outage-events-feed-{org}.rss  — incidentes por org

No hay API oficial pública documentada; estos endpoints los usa el frontend React.
Si dejan de funcionar, correr: python monitor.py --mode check --debug-html
"""

import logging
import time
from datetime import datetime

import pytz
import requests
from xml.etree import ElementTree

import config

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/html, */*",
}

ORGS_URL = "https://metastatus.com/data/orgs.json"

# Orgs de Meta Ads que nos interesan monitorear
ADS_ORG_IDS = {
    "ads-manager",       # Facebook Ads Manager
    "marketing-api",     # Marketing API
    "fbs",               # Meta Business Suite
    "ctx",               # Messaging Ads (Click to WhatsApp, etc.)
    "ig-boost",          # Instagram Boost
}

# Mapeo de texto de estado → severidad interna
STATUS_MAP = {
    "no known issues": "none",
    "resolved": "none",
    "no known issue": "none",
    "disruption": "minor",
    "degraded": "minor",
    "partial outage": "minor",
    "outage": "major",
    "major outage": "major",
    "investigating": "minor",
    "identified": "minor",
    "monitoring": "minor",
}


def _normalize_status(raw: str) -> str:
    key = raw.strip().lower()
    for pattern, severity in STATUS_MAP.items():
        if pattern in key:
            return severity
    # Si no matchea ningún patrón conocido pero tampoco es "no known issues", es unknown
    return "unknown"


def _fetch_json(print_raw: bool = False) -> list:
    """Descarga orgs.json con reintentos."""
    last_error = None
    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            logger.info("Conectando a %s (intento %d/%d)", ORGS_URL, attempt, config.MAX_RETRIES)
            resp = requests.get(ORGS_URL, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            if print_raw:
                import json
                print("\n" + "=" * 80)
                print("JSON CRUDO DE metastatus.com/data/orgs.json")
                print("=" * 80)
                print(json.dumps(data, indent=2))
                print("=" * 80 + "\n")
            return data
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            logger.warning("Intento %d fallido: %s", attempt, exc)
            if attempt < config.MAX_RETRIES:
                time.sleep(config.RETRY_DELAY_SECONDS)

    raise ConnectionError(
        f"No se pudo obtener datos de {ORGS_URL} "
        f"tras {config.MAX_RETRIES} intentos. Último error: {last_error}"
    )


def _fetch_rss_incidents(org_id: str) -> list[str]:
    """Descarga el feed RSS de incidentes para un org y devuelve títulos activos."""
    url = f"https://metastatus.com/outage-events-feed-{org_id}.rss"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        root = ElementTree.fromstring(resp.content)
        channel = root.find("channel")
        if channel is None:
            return []
        items = channel.findall("item")
        incidents = []
        for item in items:
            title_el = item.find("title")
            if title_el is not None and title_el.text:
                incidents.append(title_el.text.strip())
        return incidents
    except Exception as exc:
        logger.warning("No se pudo obtener RSS para %s: %s", org_id, exc)
        return []


def _parse(orgs_data: list) -> dict:
    tz = pytz.timezone(config.TIMEZONE)
    now = datetime.now(tz).isoformat()

    ads_orgs = [o for o in orgs_data if o["id"] in ADS_ORG_IDS]

    components_with_issues = []
    all_incidents = []
    worst_severity = "none"

    severity_rank = {"none": 0, "unknown": 1, "minor": 2, "major": 3}

    for org in ads_orgs:
        for svc in org.get("services", []):
            status_text = svc.get("status", "No known issues")
            severity = _normalize_status(status_text)

            if severity not in ("none",):
                components_with_issues.append({
                    "org": org["name"],
                    "name": svc["name"],
                    "status": status_text,
                    "severity": severity,
                })
                if severity_rank.get(severity, 0) > severity_rank.get(worst_severity, 0):
                    worst_severity = severity

        # Incidentes RSS solo para orgs con problemas
        if any(c["org"] == org["name"] for c in components_with_issues):
            incidents = _fetch_rss_incidents(org["id"])
            all_incidents.extend(incidents)

    # Deduplicar incidentes
    all_incidents = list(dict.fromkeys(all_incidents))

    # Determinar texto general
    if worst_severity == "none":
        overall_text = "All systems operational"
    elif worst_severity == "minor":
        overall_text = "Degraded performance"
    elif worst_severity == "major":
        overall_text = "Major outage"
    else:
        overall_text = "Unknown"

    return {
        "overall_status": worst_severity,
        "overall_text": overall_text,
        "components_with_issues": components_with_issues,
        "incidents": all_incidents,
        "final_severity": worst_severity,
        "checked_at": now,
        "source_url": config.META_STATUS_URL,
    }


def check(print_raw: bool = False) -> dict:
    """Punto de entrada principal. Devuelve dict con el estado actual."""
    orgs_data = _fetch_json(print_raw=print_raw)
    result = _parse(orgs_data)
    logger.info(
        "Estado: overall=%s | severity=%s | componentes_afectados=%d | incidents=%d",
        result["overall_text"],
        result["final_severity"],
        len(result["components_with_issues"]),
        len(result["incidents"]),
    )
    return result
