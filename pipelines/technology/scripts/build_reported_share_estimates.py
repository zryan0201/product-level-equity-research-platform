"""Build the optional source-verified reported-share revenue supplement."""

import argparse
import json
from pathlib import Path

from build_specific_product_revenue_v2 import BASE_DIR, DEFAULT_REVENUE
from product_revenue.reported_share_evidence import build

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_REVENUE / "specific_product_revenue_v4")
    parser.add_argument("--config", type=Path, default=BASE_DIR / "product_revenue_pipeline/configs/reported_share_sources_v4.json")
    args = parser.parse_args()
    print(json.dumps(build(args.output_dir, args.config), indent=2))
