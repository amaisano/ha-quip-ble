# Changelog

## Unreleased

- The older quip Smart brush (Nordic nRF52, firmware 1.x) is recognized. It gets two entities, Sessions stored on brush and Signal strength, and is never connected to. Earlier releases read its adverts as Rev Smart ones and showed a made-up battery level, activation count and firmware. Those values and the entities this brush can't fill are removed the first time it is heard after the update.
- README: the install steps start with a search for quip Smart Toothbrush in the Marketplace, now that the catalog lists it. Both Marketplace buttons use the same link.

## 0.3.1, 2026-12-12

- Last session duration is left empty when the newest stored run has no valid start time, the same as Last session.
- README: [mtheli/toothbrush-card](https://github.com/mtheli/toothbrush-card) supports `quip_ble` from `v0.41.0-beta.3`.

## 0.3.0, 2026-12-10

- New `quip_ble.get_sessions` action and Session history sensor, so dashboard cards can show a week of brushing sessions. Both read the runs already stored in Home Assistant; nothing extra connects to the brush.
- Home Assistant now keeps up to 240 runs.

## 0.2.2, 2026-12-10

- The brand icon is in the repository, so Home Assistant and the Marketplace show it.
- Marketplace install steps for Home Assistant 2026.11 and later.

## 0.2.1, 2026-12-10

First tagged release, so HACS shows a version and offers updates.

- Local Bluetooth integration for the quip Rev Smart toothbrush: battery, last session and its length, sessions today, a streak, four zone times, a Sync now button and an event for each run. It needs no quip account and no cloud.
- Auto-sync through an ESPHome Bluetooth proxy is verified on hardware.
- Install with the one-click HACS button in the README.
