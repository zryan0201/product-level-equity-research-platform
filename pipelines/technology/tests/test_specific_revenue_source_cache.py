import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_specific_product_revenue_evidence import RevenueSourceCache


class RevenueSourceCacheTests(unittest.TestCase):
    def test_exact_verified_corporate_cdn_redirect_is_allowed(self):
        owner = "https://investor.nvidia.com/files/doc_financials/2025/Q425/Q4FY25-CFO-Commentary.pdf"
        target = "https://s201.q4cdn.com/141608511/files/doc_financials/2025/Q425/Q4FY25-CFO-Commentary.pdf"
        with patch("socket.getaddrinfo", return_value=[(None, None, None, None, ("8.8.8.8", 443))]):
            RevenueSourceCache.validate_public_url(target, owner)
        with self.assertRaises(ValueError):
            RevenueSourceCache.validate_public_url(target.replace("141608511", "some-other-company"), owner)

    def test_private_destination_still_blocked_for_approved_cdn(self):
        owner = "https://investor.nvidia.com/files/doc_financials/2025/Q425/Q4FY25-CFO-Commentary.pdf"
        target = "https://s201.q4cdn.com/141608511/files/doc_financials/2025/Q425/Q4FY25-CFO-Commentary.pdf"
        with patch("socket.getaddrinfo", return_value=[(None, None, None, None, ("127.0.0.1", 443))]), self.assertRaises(ValueError):
            RevenueSourceCache.validate_public_url(target, owner, True)


if __name__ == "__main__":
    unittest.main()
