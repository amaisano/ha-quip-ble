"""Advert decoder for the older quip Smart ('astor'). The brush ID is made up."""

from __future__ import annotations

import struct
import unittest

from custom_components.quip_ble import astor
from custom_components.quip_ble.parser import QUIP_COMPANY_ID


class TestAdvert(unittest.TestCase):
    def test_older_brush(self) -> None:
        brush_id = bytes(range(8))
        raw = bytes(2) + brush_id + bytes(6) + struct.pack(">H", 330)
        adv = astor.decode_advertisement(QUIP_COMPANY_ID, raw)
        assert adv is not None
        self.assertEqual(adv.brush_uuid, brush_id.hex().upper())
        self.assertEqual(adv.total_runs, 330)

    def test_rev_smart_is_not_claimed(self) -> None:
        rev_smart = bytes.fromhex("00aabbccddeeff0601020206040000032f00")
        # The second is a Rev Smart whose address starts with 00.
        for raw in (rev_smart, bytes(2) + rev_smart[2:]):
            self.assertIsNone(astor.decode_advertisement(QUIP_COMPANY_ID, raw))

    def test_other_payloads(self) -> None:
        self.assertIsNone(astor.decode_advertisement(QUIP_COMPANY_ID, bytes(17)))
        self.assertIsNone(astor.decode_advertisement(0x004C, bytes(18)))


if __name__ == "__main__":
    unittest.main()
