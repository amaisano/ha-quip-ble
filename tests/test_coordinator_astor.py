"""An older quip Smart brush gets two sensors, one reload and no connection.

Every advert, ID and count is made up.
"""

from __future__ import annotations

import struct

from tests import ha_stubs

ha_stubs.install()

from custom_components import quip_ble  # noqa: E402
from custom_components.quip_ble import binary_sensor, button, sensor  # noqa: E402
from custom_components.quip_ble.const import ASTOR_HW_MODEL, DOMAIN  # noqa: E402
from custom_components.quip_ble.coordinator import QuipCoordinator  # noqa: E402
from custom_components.quip_ble.parser import QUIP_COMPANY_ID  # noqa: E402

from tests.common import BRUSH_ADDRESS  # noqa: E402
from tests.test_coordinator import CoordinatorTestCase, bt  # noqa: E402

BRUSH_ID = bytes(range(8))
UUID = BRUSH_ID.hex().upper()


def astor_raw(total_runs: int, head: bytes = bytes(2)) -> bytes:
    return head + BRUSH_ID + bytes(6) + struct.pack(">H", total_runs)


def rev_layout(tuple_hex: str, activations: int = 3, battery: int = 47, flags: int = 0) -> bytes:
    """A Rev Smart layout frame from a made-up address that starts with 00."""
    head = bytes.fromhex("0000bbccddee01" + tuple_hex + "020604")
    return head + activations.to_bytes(3, "big") + bytes([battery, flags])


async def keys(coordinator: QuipCoordinator) -> set[str]:
    added: list = []
    for platform in (binary_sensor, button, sensor):
        await platform.async_setup_entry(coordinator.hass, coordinator.entry, added.extend)
    return {e.entity_description.key for e in added}


class TestAstor(CoordinatorTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.h.entry.unique_id = UUID
        self.reloads = self.h.hass.config_entries.reloads

    def astor_advert(
        self, coordinator: QuipCoordinator, total_runs: int = 330, raw: bytes | None = None
    ) -> None:
        raw = raw or astor_raw(total_runs)
        info = ha_stubs.BluetoothServiceInfoBleak(
            address=BRUSH_ADDRESS,
            manufacturer_data={QUIP_COMPANY_ID: raw},
            time=ha_stubs.monotonic(),
        )
        coordinator._async_handle_advert(info, bt.BluetoothChange.ADVERTISEMENT)

    async def settle(self, coordinator: QuipCoordinator) -> None:
        """Two sessions in a row, the evidence it takes to remove entities."""
        self.astor_advert(coordinator, 329)
        self.astor_advert(coordinator, 330)
        self.assertEqual(self.reloads, ["entry1"])

    async def test_second_session_reloads_once(self) -> None:
        coordinator = await self.setup_entry()
        self.astor_advert(coordinator)
        self.astor_advert(coordinator)
        self.assertEqual(coordinator.values()["stored_sessions"], 330)
        self.assertEqual(self.reloads, [])
        self.astor_advert(coordinator, 331)
        self.assertEqual(self.reloads, ["entry1"])
        # The model survives the reload, so the next setup does not ask again.
        await quip_ble.async_unload_entry(self.h.hass, self.h.entry)
        coordinator = await self.setup_entry()
        for total_runs in (332, 333, 334):
            self.astor_advert(coordinator, total_runs)
            self.assertEqual(self.reloads, ["entry1"])
            self.assertEqual(coordinator.values()["stored_sessions"], total_runs)

    async def test_lost_store_write_does_not_reload_again(self) -> None:
        self.seed_store(hw_model="050607", battery_percent=1, activations=7, firmware_version="0.0.0")
        saved = dict(ha_stubs.FAKE_STORAGE)
        coordinator = await self.setup_entry()
        await self.settle(coordinator)
        for _ in range(3):
            await quip_ble.async_unload_entry(self.h.hass, self.h.entry)
            # What a full disk leaves: Home Assistant logs the error and goes on.
            ha_stubs.FAKE_STORAGE.clear()
            ha_stubs.FAKE_STORAGE.update(saved)
            coordinator = await self.setup_entry()
            self.assertEqual(coordinator.state.hw_model, ASTOR_HW_MODEL)
            self.assertIsNone(coordinator.values()["battery"])
            self.assertEqual(len(await keys(coordinator)), 2)
            self.astor_advert(coordinator)
        self.assertEqual(self.reloads, ["entry1"])

    async def test_other_layouts_from_the_same_brush_are_ignored(self) -> None:
        coordinator = await self.setup_entry()
        await self.settle(coordinator)
        await quip_ble.async_unload_entry(self.h.hass, self.h.entry)
        coordinator = await self.setup_entry()
        for raw in (astor_raw(331) + b"\0", astor_raw(331, b"\x01\0"), astor_raw(331, b"\0\x01")):
            self.astor_advert(coordinator, raw=raw)
            self.assertEqual(coordinator.state.hw_model, ASTOR_HW_MODEL)
            self.assertIsNone(coordinator.values()["battery"])
            self.assertEqual(coordinator.values()["stored_sessions"], 330)
            self.astor_advert(coordinator)
        self.assertEqual(self.reloads, ["entry1"])

    async def test_only_its_own_entities(self) -> None:
        coordinator = await self.setup_entry()
        self.assertEqual(len(await keys(coordinator)), 24)
        self.astor_advert(coordinator)
        self.assertEqual(len(await keys(coordinator)), 24)
        self.astor_advert(coordinator, 331)
        self.assertEqual(await keys(coordinator), {"stored_sessions", "signal_strength"})

    async def test_upgrade_clears_misread_values_and_entities(self) -> None:
        # An earlier release read bytes 7 to 9 as the hardware tuple.
        self.seed_store(hw_model="050607", battery_percent=1, activations=7, firmware_version="0.0.0")
        registry = self.h.hass.entity_registry
        for key in ("battery", "motor_activations", "sync", "stored_sessions", "signal_strength"):
            registry.add(f"sensor.{key}", DOMAIN, "entry1", f"{UUID}-{key}")
        registry.add("sensor.other", DOMAIN, "entry2", "other-battery")
        self.h.hass.device_registry.devices["dev1"] = ha_stubs.DeviceEntry(
            id="dev1", identifiers={(DOMAIN, UUID)}, model="Smart", sw_version="0.0.0"
        )
        coordinator = await self.setup_entry()
        self.assertEqual(len(registry.entities), 6)
        self.astor_advert(coordinator)
        device = self.h.hass.device_registry.devices["dev1"]
        self.assertEqual((device.model, device.sw_version), ("Smart (older)", None))
        self.assertIsNone(coordinator.values()["battery"])
        # The made-up values are gone at once, the entities one session later.
        # Restarting Home Assistant in between keeps the first advert.
        await quip_ble.async_unload_entry(self.h.hass, self.h.entry)
        coordinator = await self.setup_entry()
        self.assertEqual(len(registry.entities), 6)
        self.astor_advert(coordinator, 331)
        await quip_ble.async_unload_entry(self.h.hass, self.h.entry)
        coordinator = await self.setup_entry()
        self.assertEqual(
            set(registry.entities), {"sensor.stored_sessions", "sensor.signal_strength", "sensor.other"}
        )
        self.assertEqual(coordinator.state.hw_model, ASTOR_HW_MODEL)
        self.assertIsNone(coordinator.values()["battery"])

    async def test_never_connects(self) -> None:
        coordinator = await self.setup_entry()
        self.astor_advert(coordinator)
        await self.drain(coordinator)
        self.assertEqual(await coordinator.async_request_sync(), "unsupported")
        self.assertEqual(self.h.clients, [])

    async def test_unlisted_tuple_on_the_rev_layout_loses_nothing(self) -> None:
        # Such a frame fits the older layout byte for byte. No brush like this
        # is known; the address and tuples are made up.
        for tuple_hex in ("060103", "070102", "050607"):
            with self.subTest(tuple_hex=tuple_hex):
                self.h.entry.data = {"address": BRUSH_ADDRESS}
                self.h.entry.unique_id = rev_layout(tuple_hex)[2:10].hex().upper()
                self.seed_store(hw_model=tuple_hex, battery_percent=47, activations=3, firmware_version="2.6.4")
                coordinator = await self.setup_entry()
                frames = [
                    # Flags to 1 and back, battery up and down, then a run.
                    dict(), dict(flags=1), dict(), dict(battery=48), dict(battery=45),
                    dict(battery=45, flags=1), dict(activations=4, battery=44), dict(activations=5, battery=43),
                ]
                for frame in frames:
                    self.astor_advert(coordinator, raw=rev_layout(tuple_hex, **frame))
                    self.assertEqual(coordinator.state.hw_model, tuple_hex)
                    self.assertEqual(coordinator.state.activations, frame.get("activations", 3))
                    self.assertEqual(coordinator.state.firmware_version, "2.6.4")
                    self.assertIsNone(coordinator.values()["stored_sessions"])
                self.assertEqual(coordinator.values()["battery"], 43)
                self.assertEqual(len(await keys(coordinator)), 24)
                self.assertEqual(self.reloads, [])

    async def test_unlisted_tuple_with_an_unseen_flag_keeps_its_entities(self) -> None:
        self.h.entry.unique_id = rev_layout("060103")[2:10].hex().upper()
        coordinator = await self.setup_entry()
        for activations in (3, 4, 4, 5):
            self.astor_advert(coordinator, raw=rev_layout("060103", activations, flags=8))
        # The bytes that never change on the older brush did, so it isn't one.
        self.assertEqual(coordinator.values()["battery"], 47)
        self.assertEqual(coordinator.values()["motor_activations"], 5)
        self.assertIsNone(coordinator.values()["stored_sessions"])
        self.assertEqual(len(await keys(coordinator)), 24)
        self.assertEqual(self.reloads, [])

    async def test_only_the_next_count_settles_it(self) -> None:
        coordinator = await self.setup_entry()
        # A missed session, a lower count, and counts whose last byte is 0 or 1.
        for total_runs in (330, 332, 331, 511, 512, 513):
            self.astor_advert(coordinator, total_runs)
            self.assertEqual(coordinator.values()["stored_sessions"], total_runs)
            self.assertEqual(self.reloads, [])
        self.assertEqual(len(await keys(coordinator)), 24)
        self.astor_advert(coordinator, 514)
        self.assertEqual(self.reloads, ["entry1"])

    async def test_count_that_fits_both_layouts_waits_for_the_next(self) -> None:
        coordinator = await self.setup_entry()
        for total_runs in (256, 257):
            self.astor_advert(coordinator, total_runs)
            self.assertIsNone(coordinator.values()["stored_sessions"])
        self.astor_advert(coordinator, 258)
        self.assertEqual(coordinator.values()["stored_sessions"], 258)
        self.assertIsNone(coordinator.values()["battery"])
        self.assertEqual(self.reloads, ["entry1"])

    async def test_missed_sessions_keep_the_misread_values(self) -> None:
        # docs/02 section 5: first heard at 256, the next count one higher is 261.
        coordinator = await self.setup_entry()
        for total_runs in (256, 258, 260):
            self.astor_advert(coordinator, total_runs)
            self.assertEqual(coordinator.values()["battery"], 1)
            self.assertIsNotNone(coordinator.values()["motor_activations"])
            self.assertIsNotNone(coordinator.state.firmware_version)
            self.assertIsNone(coordinator.values()["stored_sessions"])
            self.assertEqual(self.reloads, [])
        self.astor_advert(coordinator, 261)
        self.assertIsNone(coordinator.values()["battery"])
        self.assertIsNone(coordinator.values()["motor_activations"])
        self.assertIsNone(coordinator.state.firmware_version)
        self.assertEqual(coordinator.values()["stored_sessions"], 261)
        self.assertEqual(self.reloads, ["entry1"])

    async def test_rev_smart_store_has_no_new_key(self) -> None:
        self.h.entry.unique_id = rev_layout("060102")[2:10].hex().upper()
        coordinator = await self.setup_entry()
        self.astor_advert(coordinator, raw=rev_layout("060102", flags=1))
        self.assertEqual(coordinator.state.hw_model, "060102")
        self.assertNotIn("astor_seen", coordinator.state.to_store())
        self.assertEqual(self.h.entry.data, {"address": BRUSH_ADDRESS})
