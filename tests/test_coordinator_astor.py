"""An older quip Smart brush gets two sensors, one reload and no connection."""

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

    async def test_first_advert_reloads_once(self) -> None:
        coordinator = await self.setup_entry()
        self.astor_advert(coordinator)
        self.astor_advert(coordinator, 331)
        self.assertEqual(self.reloads, ["entry1"])
        # The model survives the reload, so the next setup does not ask again.
        await quip_ble.async_unload_entry(self.h.hass, self.h.entry)
        coordinator = await self.setup_entry()
        self.astor_advert(coordinator, 332)
        self.assertEqual(self.reloads, ["entry1"])
        self.assertEqual(coordinator.values()["stored_sessions"], 332)

    async def test_lost_store_write_does_not_reload_again(self) -> None:
        self.seed_store(hw_model="050607", battery_percent=1, activations=7, firmware_version="0.0.0")
        saved = dict(ha_stubs.FAKE_STORAGE)
        coordinator = await self.setup_entry()
        self.astor_advert(coordinator)
        self.assertEqual(self.reloads, ["entry1"])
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
        self.astor_advert(coordinator)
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
