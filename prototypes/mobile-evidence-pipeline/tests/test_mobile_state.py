from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import build_mobile_agent_state as mobile
from scripts.utils_io import write_json


class MobileStateTests(TestCase):
    def test_clean_checkout_only_needs_the_completed_ciena_payload(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            payload_path = root / "data/processed/app_dashboard_payload.json"
            state_path = root / "data/processed/mobile_agent_app_state.json"
            routing = {"profile_label": "Networking", "support_level": "full"}
            write_json(payload_path, {
                "anchor_company_id": "ciena",
                "anchor_company_name": "Ciena",
                "generated_at": "2026-01-01T00:00:00+00:00",
                "company_snapshot": {
                    "company_id": "ciena", "name": "Ciena", "ticker": "CIEN",
                    "routing_decision": routing, "description": "Optical networking",
                },
                "review_queue": {"candidate_for_review_count": 1, "needs_review_count": 0},
                "comparison_hub": {"comparison_count": 1},
                "peer_universe": {"eligible_company_count": 1},
            })
            with patch.multiple(
                mobile, BASE_DIR=root, APP_PAYLOAD_PATH=payload_path,
                company_master_path=lambda key: root / key / "master.json",
                company_routing_path=lambda key: root / key / "routing.json",
            ):
                cold_start = mobile.build_mobile_agent_state(output_path=state_path)
                self.assertEqual([j["ticker"] for j in cold_start["recent_jobs"]], ["CIEN"])
                self.assertEqual(cold_start["featured_company"]["active_payload_path"],
                                 "data/processed/app_dashboard_payload.json")

                write_json(root / "robinhood/master.json", {
                    "company_id": "robinhood", "name": "Robinhood", "ticker": "HOOD",
                    "description": "Brokerage",
                })
                write_json(root / "robinhood/routing.json", routing)
                warm_start = mobile.build_mobile_agent_state(output_path=state_path)
                self.assertEqual([j["ticker"] for j in warm_start["recent_jobs"]], ["CIEN", "HOOD"])
