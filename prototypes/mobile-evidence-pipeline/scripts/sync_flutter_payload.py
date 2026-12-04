"""Copy processed JSON payloads into the Flutter asset bundle."""

from __future__ import annotations

import shutil
from pathlib import Path

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.config import (
    APP_PAYLOAD_PATH,
    FLUTTER_ASSET_DATA_DIR,
    MOBILE_AGENT_STATE_PATH,
)

FLUTTER_PAYLOAD_ASSET_PATH = FLUTTER_ASSET_DATA_DIR / "app_dashboard_payload.json"
FLUTTER_MOBILE_STATE_ASSET_PATH = (
    FLUTTER_ASSET_DATA_DIR / "mobile_agent_app_state.json"
)


def sync_flutter_payload() -> Path:
    """Copy the current processed app payload into the Flutter assets directory."""
    FLUTTER_PAYLOAD_ASSET_PATH.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(APP_PAYLOAD_PATH, FLUTTER_PAYLOAD_ASSET_PATH)
    return FLUTTER_PAYLOAD_ASSET_PATH


def sync_flutter_mobile_state() -> Path:
    """Copy the current mobile app state payload into the Flutter assets directory."""
    FLUTTER_MOBILE_STATE_ASSET_PATH.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(MOBILE_AGENT_STATE_PATH, FLUTTER_MOBILE_STATE_ASSET_PATH)
    return FLUTTER_MOBILE_STATE_ASSET_PATH


def sync_flutter_assets() -> dict[str, Path]:
    """Sync every Flutter-facing JSON asset that the app currently depends on."""
    return {
        "app_dashboard_payload": sync_flutter_payload(),
        "mobile_agent_app_state": sync_flutter_mobile_state(),
    }


def main() -> None:
    output_paths = sync_flutter_assets()
    print("Synced Flutter assets:")
    for label, path in output_paths.items():
        print(f"{label}: {path}")


if __name__ == "__main__":
    main()
