import unittest
import sys
from pathlib import Path

# Add project path to sys.path
PROJECT_DIR = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from app.services.vsignals_service import get_stock_info

class TestVSignalsValuation(unittest.TestCase):
    def test_stock_info_valuation_data(self):
        # Test 688016.SH (心脉医疗)
        info_xinmai = get_stock_info("688016.SH")
        self.assertIsNotNone(info_xinmai)
        self.assertEqual(info_xinmai["code"], "688016.SH")
        self.assertEqual(info_xinmai["name"], "心脉医疗")
        
        # Verify valuation metrics are present
        self.assertIn("trailingPE", info_xinmai)
        self.assertIn("priceToBook", info_xinmai)
        self.assertIn("dividendYield", info_xinmai)
        
        print("\n688016.SH Valuation Metrics:")
        print(f"PE (trailing): {info_xinmai['trailingPE']}")
        print(f"PB: {info_xinmai['priceToBook']}")
        print(f"Dividend Yield: {info_xinmai['dividendYield']}")
        
        # Test 600392.SH (盛和资源)
        info_shenghe = get_stock_info("600392.SH")
        self.assertIsNotNone(info_shenghe)
        self.assertEqual(info_shenghe["code"], "600392.SH")
        self.assertEqual(info_shenghe["name"], "盛和资源")
        
        print("\n600392.SH Valuation Metrics:")
        print(f"PE (trailing): {info_shenghe['trailingPE']}")
        print(f"PB: {info_shenghe['priceToBook']}")
        print(f"Dividend Yield: {info_shenghe['dividendYield']}")
        
        # Assert at least one of these values is numeric (not None) as VSignals has data
        self.assertTrue(
            isinstance(info_xinmai["trailingPE"], (int, float)) or info_xinmai["trailingPE"] is None
        )
        self.assertTrue(
            isinstance(info_xinmai["priceToBook"], (int, float))
        )
        self.assertTrue(
            isinstance(info_xinmai["dividendYield"], (int, float))
        )

if __name__ == "__main__":
    unittest.main()
