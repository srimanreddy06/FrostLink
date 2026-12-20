"""AWS Lambda scheduled handler triggered by Amazon EventBridge for expiry and weather checks."""

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.integrations.aws_adapters import publish_sns_alert
from app.integrations.weather_client import DEMO_AREA_WEATHER, fetch_area_weather_sync
from app.repositories.factory import create_store
from app.services.expiry_service import run_expiry_scan


def lambda_handler(event, _context):
    """Run scheduled expiry quarantine and cold-wave monitoring checks using active store."""
    store = create_store()
    try:
        expiry_report = run_expiry_scan(store, warning_window_days=14, notify=True)
        cold_alerts = []
        for code, cfg in DEMO_AREA_WEATHER.items():
            temp_c, wind_kmh, min_fc, src = fetch_area_weather_sync(
                code, cfg["area_name"], cfg["lat"], cfg["lon"]
            )
            if min_fc <= -5.0:
                cold_alerts.append({"area_code": code, "temp_c": temp_c, "min_24h_c": min_fc, "source": src})

        if cold_alerts:
            publish_sns_alert(
                "FrostLink Scheduled Cold-Wave Alert",
                f"Sub-zero forecast detected in {len(cold_alerts)} zone(s): {json.dumps(cold_alerts)}",
            )

        return {
            "statusCode": 200,
            "body": json.dumps(
                {
                    "expiring_soon_count": len(expiry_report["expiring_soon"]),
                    "newly_expired_count": len(expiry_report["newly_expired"]),
                    "cold_alerts": cold_alerts,
                }
            ),
        }
    finally:
        store.close()
