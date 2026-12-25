"""Capture scrubber of tools/quip_ble_probe.py. Every ID and address is made up."""

from __future__ import annotations

import json
import unittest

from custom_components.quip_ble import astor
from custom_components.quip_ble.parser import QUIP_COMPANY_ID
from tools import quip_ble_probe as probe

ADDRESS = "aa:bb:cc:00:00:01"
BRUSH_ID = bytes(range(0x11, 0x19))
CONSTANT = bytes(range(0x21, 0x27))
OLDER = bytes(2) + BRUSH_ID + CONSTANT + (330).to_bytes(2, "big")
REV = bytes.fromhex("00" + "aabbcc000001" + "060102" + "020604" + "000003" + "2f00")


def record(raw: bytes) -> dict:
    return {"address": ADDRESS, "mfg": {"0x07F8": raw.hex()}, "adv_decoded": {}}


class TestScrubber(unittest.TestCase):
    def test_older_brush(self) -> None:
        (out,) = probe.scrub_records([record(OLDER)])
        self.assertEqual(out["mfg"]["0x07F8"], "0000" + "aabbccddeeff" + "00" * 8 + "014a")
        text = json.dumps(out)
        for part in (BRUSH_ID, BRUSH_ID[-3:], CONSTANT, CONSTANT[:3]):
            self.assertNotIn(part.hex(), text)
        # The layout and the count survive, and nothing is read as a battery level.
        adv = astor.decode_advertisement(QUIP_COMPANY_ID, bytes.fromhex(out["mfg"]["0x07F8"]))
        assert adv is not None
        self.assertEqual(adv.total_runs, 330)
        self.assertEqual(out["adv_decoded"]["total_runs"], 330)
        self.assertNotIn("battery_percent", out["adv_decoded"])

    def test_older_brush_with_zero_constant_bytes(self) -> None:
        raw = bytes(2) + BRUSH_ID + bytes(6) + bytes.fromhex("014a")
        (out,) = probe.scrub_records([record(raw)])
        self.assertNotIn(BRUSH_ID.hex(), json.dumps(out))

    def test_older_brush_id_left_elsewhere_is_caught(self) -> None:
        for left in (BRUSH_ID, BRUSH_ID[::-1]):
            with self.assertRaises(RuntimeError):
                probe.scrub_records([record(OLDER), {"event": "gatt_rx", "hex": "00" + left.hex()}])

    def test_rev_smart_is_scrubbed_as_before(self) -> None:
        (out,) = probe.scrub_records([record(REV)])
        self.assertEqual(out["address"], probe.PLACEHOLDER_MAC)
        self.assertEqual(out["mfg"]["0x07F8"], "00" + "aabbccddeeff" + REV[7:].hex())
        self.assertEqual(
            out["adv_decoded"],
            {
                "brush_uuid": "BBCCDDEEFF060102",
                "mac_prefix_hex": "AABBCCDDEEFF",
                "firmware_version": "2.6.4",
                "lifetime_motor_activations": 3,
                "battery_percent": 47,
                "flags": 0,
                "is_charging": False,
            },
        )


if __name__ == "__main__":
    unittest.main()
