"""Run the accuracy-first product revenue intelligence v2 shadow pipeline."""

from __future__ import annotations

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = PROJECT_ROOT / "product_revenue_pipeline" / "src"
sys.path.insert(0, str(SOURCE_DIR))

from product_revenue.pipeline_v2 import main  # noqa: E402


if __name__ == "__main__":
    main()
