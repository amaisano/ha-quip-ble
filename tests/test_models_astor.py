"""The passive path recognises astor brushes without connecting to them.

These exercise the pure model layer only (no Home Assistant import): advert
dispatch, model naming, title, and the astor branch of QuipState. The brush
ID and run count are made up.
"""

from __future__ import annotations

from datetime import date
import struct
import unittest

from custom_components.quip_ble.astor import AstorAdvertisement
from custom_components.quip_ble.const import (
    ASTOR_HW_MODEL,
    KEY_STORED_SESSIONS,
    VERIFIED_SYNC_HW_MODELS,
)
from custom_components.quip_ble.models import (
    QuipState,
    brush_title,
    decode_manufacturer_data,
    hw_model_id,
    model_name,
    sensor_values,
)
from custom_components.quip_ble.parser import QUIP_COMPANY_ID, QuipAdvertisement

BRUSH_ID = bytes(range(8))
ASTOR_RAW = bytes(2) + BRUSH_ID + bytes(6) + struct.pack(">H", 330)
# A Rev Smart advert with a placeholder address (hardware tuple 060102 at bytes 7..9).
REV_RAW = bytes.fromhex("00aabbccddeeff0601020206040000032f00")


def md(raw: bytes) -> dict[int, bytes]:
    return {QUIP_COMPANY_ID: raw}


class TestDispatch(unittest.TestCase):
    def test_astor_advert_decodes_to_astor(self) -> None:
        adv = decode_manufacturer_data(md(ASTOR_RAW))
        assert isinstance(adv, AstorAdvertisement)
        self.assertEqual(adv.brush_uuid, BRUSH_ID.hex().upper())
        self.assertEqual(adv.total_runs, 330)

    def test_rev_advert_still_decodes_to_rev(self) -> None:
        adv = decode_manufacturer_data(md(REV_RAW))
        assert isinstance(adv, QuipAdvertisement)
        self.assertEqual(adv.mac_prefix_hex.lower(), "aabbccddeeff")

    def test_frame_that_fits_both_layouts_reads_as_rev(self) -> None:
        # The Rev Smart layout with a made-up tuple and an address starting 00.
        raw = bytes(2) + REV_RAW[2:7] + bytes.fromhex("060103") + REV_RAW[10:]
        adv = decode_manufacturer_data(md(raw))
        assert isinstance(adv, QuipAdvertisement)
        self.assertEqual(brush_title(adv, hw_model_id(md(raw), adv)), "quip Smart EEFF")

    def test_no_quip_manufacturer_data(self) -> None:
        self.assertIsNone(decode_manufacturer_data({0x004C: bytes(18)}))


class TestModelNaming(unittest.TestCase):
    def test_astor_model_id_and_name(self) -> None:
        adv = decode_manufacturer_data(md(ASTOR_RAW))
        self.assertEqual(hw_model_id(md(ASTOR_RAW), adv), ASTOR_HW_MODEL)
        self.assertEqual(model_name(ASTOR_HW_MODEL), "Smart (older)")

    def test_rev_model_id_unchanged(self) -> None:
        adv = decode_manufacturer_data(md(REV_RAW))
        self.assertEqual(hw_model_id(md(REV_RAW), adv), "060102")
        self.assertEqual(model_name("060102"), "Rev Smart")

    def test_astor_title_uses_brush_uuid_tail(self) -> None:
        adv = decode_manufacturer_data(md(ASTOR_RAW))
        self.assertEqual(brush_title(adv, ASTOR_HW_MODEL), "quip Smart (older) 0607")

    def test_astor_never_syncs(self) -> None:
        # Out of the verified set means the coordinator never connects.
        self.assertNotIn(ASTOR_HW_MODEL, VERIFIED_SYNC_HW_MODELS)


class TestAstorState(unittest.TestCase):
    def test_apply_astor_advertisement(self) -> None:
        state = QuipState()
        adv = decode_manufacturer_data(md(ASTOR_RAW))
        state.apply_astor_advertisement(adv)
        self.assertEqual(state.hw_model, ASTOR_HW_MODEL)
        self.assertEqual(state.stored_run_count, 330)

    def test_values_misread_by_earlier_releases_are_cleared(self) -> None:
        state = QuipState(
            hw_model="070000", battery_percent=1, activations=0, firmware_version="0.0.0"
        )
        state.apply_astor_advertisement(decode_manufacturer_data(md(ASTOR_RAW)))
        self.assertIsNone(state.battery_percent)
        self.assertIsNone(state.activations)
        self.assertIsNone(state.firmware_version)

    def test_stored_sessions_sensor_reflects_run_count(self) -> None:
        state = QuipState()
        state.apply_astor_advertisement(decode_manufacturer_data(md(ASTOR_RAW)))
        values = sensor_values(state, today=date(2026, 12, 23), rssi=-60)
        self.assertEqual(values[KEY_STORED_SESSIONS], 330)


if __name__ == "__main__":
    unittest.main()
