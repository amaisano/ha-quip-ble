"""Advert decoder for the older quip Smart brush (Nordic nRF52, firmware 1.x).

It shares the Rev Smart's company ID and advert length, but not its layout
(docs/02 section 5). quip's own name for this hardware is "astor".

Nothing here imports Home Assistant or opens a connection.
"""

from __future__ import annotations

from dataclasses import dataclass

from .const import HW_MODEL_NAMES, REV_ADVERT_FLAGS
from .parser import QUIP_COMPANY_ID

ADVERT_SIZE = 18


@dataclass(frozen=True)
class AstorAdvertisement:
    """Passive advert. It carries no battery level or firmware version."""

    brush_uuid: str
    constant: str
    total_runs: int

    @property
    def fits_rev_layout(self) -> bool:
        """True when the last byte could also be the flags of a Rev Smart layout."""
        return self.total_runs & 0xFF in REV_ADVERT_FLAGS


def decode_advertisement(company_id: int, payload: bytes) -> AstorAdvertisement | None:
    """Decode `00 00 | brush_uuid (8) | constant (6) | total_runs u16`, or return None.

    The first 16 bytes never change for a brush. The Rev Smart sends its
    hardware tuple in bytes 7 to 9, so a known tuple there rules this model out.
    A tuple nobody has listed yet doesn't, so a match is not proof by itself: see
    QuipState.read_advertisement.
    """
    if company_id != QUIP_COMPANY_ID or len(payload) != ADVERT_SIZE:
        return None
    if payload[:2] != b"\x00\x00" or payload[7:10].hex() in HW_MODEL_NAMES:
        return None
    return AstorAdvertisement(
        brush_uuid=payload[2:10].hex().upper(),
        constant=payload[10:16].hex(),
        total_runs=int.from_bytes(payload[16:18], "big"),
    )
