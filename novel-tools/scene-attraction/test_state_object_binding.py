# -*- coding: utf-8 -*-
import unittest
from state_object_binding import binding_compatibility, object_binding_keys


class StateObjectBindingTests(unittest.TestCase):
    def test_exact_identifier_binds_same_object(self):
        result = binding_compatibility(
            "罗青拿到合同编号A-7789，合同已经生效。",
            "合同编号A-7789被撤销，款项未到账。")
        self.assertTrue(result["compatible"])
        self.assertEqual(result["shared_binding_keys"]["identifier"], ["a-7789"])

    def test_different_contract_identifier_blocks_false_link(self):
        result = binding_compatibility(
            "罗青拿到合同编号A-7789，合同已经生效。",
            "罗青把合同编号B-9912交给警方，警方登记入库。")
        self.assertFalse(result["compatible"])
        self.assertIn("identifier", result["conflicting_binding_types"])

    def test_missing_identifier_blocks_weak_character_only_link(self):
        result = binding_compatibility(
            "罗青拿到合同编号A-7789，合同已经生效。",
            "罗青把合同交给警方，警方登记入库。")
        self.assertFalse(result["compatible"])
        self.assertIn("identifier", result["missing_binding_types"])

    def test_same_amount_required_when_amount_is_explicit(self):
        result = binding_compatibility("罗青收到款项50000元。",
                                       "罗青退回款项30000元。")
        self.assertFalse(result["compatible"])
        self.assertIn("amount", result["conflicting_binding_types"])

    def test_unkeyed_text_uses_legacy_lexical_fallback(self):
        result = binding_compatibility("罗青决定离开仓库。",
                                       "罗青随后离开仓库。")
        self.assertTrue(result["compatible"])
        self.assertFalse(result["has_strong_binding"])


if __name__ == "__main__":
    unittest.main()
