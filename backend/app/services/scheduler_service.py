"""APScheduler background job runner with DB lock deduplication across workers."""

from datetime import datetime, timezone
from typing import Any, Dict, Optional
from apscheduler.schedulers.background import BackgroundScheduler

from app.algorithms.aid_sync import detect_surplus_and_shortages
from app.config.logging_config import logger
from app.config.settings import get_settings
from app.integrations.weather_client import DEMO_AREA_WEATHER, fetch_area_weather_sync
from app.repositories.base import FrostLinkStore
from app.repositories.factory import create_store
from app.services.audit_service import create_notification
from app.services.expiry_service import run_expiry_scan

_scheduler: Optional[BackgroundScheduler] = None


def run_all_scheduled_checks(store: FrostLinkStore) -> Dict[str, Any]:
    """Execute scheduled weather, shortage, expiry, delivery, and emergency request checks safely once."""
    if not store.acquire_job_lock("frostlink_periodic_monitor", lock_seconds=240):
        return {"skipped": True, "reason": "Scheduled check already running or recently completed."}

    try:
        # 1. Expiry scan & quarantine
        expiry_report = run_expiry_scan(store, warning_window_days=14, notify=True)

        # 2. Weather & cold-wave check
        cold_alerts = []
        for code, cfg in DEMO_AREA_WEATHER.items():
            try:
                temp_c, wind_kmh, min_fc, src = fetch_area_weather_sync(
                    code, cfg["area_name"], cfg["lat"], cfg["lon"]
                )
                if min_fc <= -5.0:
                    cold_alerts.append({"area_code": code, "temp_c": temp_c, "min_24h_c": min_fc, "source": src})
            except Exception as exc:
                logger.warning("Scheduled weather check skipped for %s: %s", code, exc)

        if cold_alerts:
            create_notification(
                store,
                role_target="ngo",
                title=f"Scheduled Cold-Wave Alert ({len(cold_alerts)} Zone(s))",
                message=f"Sub-zero forecast detected in {', '.join(c['area_code'] for c in cold_alerts)}.",
                category="weather",
                severity="critical",
            )

        # 3. Inventory shortages
        supply = detect_surplus_and_shortages(store)
        critical_shortages = [s for s in supply["shortages"] if s["urgency_score"] >= 75]
        if critical_shortages:
            create_notification(
                store,
                role_target="ngo",
                title=f"Shortage Monitor: {len(critical_shortages)} Critical Deficit(s)",
                message="AidSync detected critical unmet demand requiring allocation or inter-NGO transfer.",
                category="inventory",
                severity="warning",
            )

        # 4. Pending unassigned deliveries
        pending_deliveries = store.list_deliveries(status="Pending Assignment")
        if pending_deliveries:
            create_notification(
                store,
                role_target="volunteer",
                title=f"{len(pending_deliveries)} Delivery Assignment(s) Waiting",
                message="Unassigned relief shipments are ready for volunteer pickup.",
                category="delivery",
                severity="info",
            )

        # 5. Emergency / critical relief requests
        critical_reqs = [
            r for r in store.list_requests(status_in=["Pending", "Verified", "Partially Fulfilled"])
            if r.get("priority_level") == "Critical"
        ]

        summary = {
            "skipped": False,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "expiring_soon_count": len(expiry_report["expiring_soon"]),
            "newly_expired_count": len(expiry_report["newly_expired"]),
            "cold_alert_zones": len(cold_alerts),
            "critical_shortages": len(critical_shortages),
            "pending_deliveries": len(pending_deliveries),
            "critical_requests": len(critical_reqs),
        }
        store.release_job_lock("frostlink_periodic_monitor", "success", summary)
        return summary
    except Exception as exc:
        store.release_job_lock("frostlink_periodic_monitor", "failed", {"error": str(exc)})
        raise


def _scheduled_job_tick() -> None:
    store = create_store()
    try:
        res = run_all_scheduled_checks(store)
        logger.info("Scheduled monitor tick completed: %s", res)
    except Exception as exc:
        logger.error("Scheduled monitor tick failed: %s", exc)
    finally:
        store.close()


def start_scheduler() -> None:
    """Start APScheduler with single-instance coalescing in non-serverless environments."""
    global _scheduler
    settings = get_settings()
    if settings.is_vercel:
        logger.info("APScheduler disabled in Vercel serverless environment; scheduled checks run via Vercel Cron.")
        return
    if not settings.scheduler_enabled:
        return
    if _scheduler and _scheduler.running:
        return

    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(
        _scheduled_job_tick,
        trigger="interval",
        minutes=max(1, settings.scheduler_interval_minutes),
        id="frostlink_periodic_monitor",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    _scheduler.start()
    logger.info("APScheduler started (interval=%s min).", settings.scheduler_interval_minutes)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("APScheduler stopped.")
