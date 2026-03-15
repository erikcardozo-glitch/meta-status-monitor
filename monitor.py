"""
Meta Ads Status Monitor

Modos de ejecución:
    python monitor.py --mode check         # Chequeo único (alerta si hay problema)
    python monitor.py --mode daily-report  # Reporte diario completo
"""

import argparse
import logging
import sys

import config
import checker
import notifier

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("monitor")


def run_check() -> None:
    logger.info("Ejecutando check de estado...")
    try:
        status = checker.check()
    except ConnectionError as exc:
        logger.error("Error de conexión: %s", exc)
        notifier.send_scraping_error(str(exc))
        return

    severity = status["final_severity"]
    has_problem = severity not in ("none",)

    if has_problem:
        logger.warning("Problema detectado: %s — enviando alerta.", severity)
        notifier.send_alert(status)
    else:
        logger.info("Estado: %s — todo operativo.", severity)


def run_daily_report() -> None:
    logger.info("Ejecutando reporte diario...")
    try:
        status = checker.check()
    except ConnectionError as exc:
        logger.error("Error de conexión: %s", exc)
        notifier.send_scraping_error(str(exc))
        return
    notifier.send_daily_report(status)


def main() -> None:
    parser = argparse.ArgumentParser(description="Meta Ads Status Monitor")
    parser.add_argument(
        "--mode",
        choices=["check", "daily-report"],
        default="check",
    )
    args = parser.parse_args()

    try:
        config.validate()
    except EnvironmentError as exc:
        logger.error("%s", exc)
        sys.exit(1)

    if args.mode == "check":
        run_check()
    elif args.mode == "daily-report":
        run_daily_report()


if __name__ == "__main__":
    main()
