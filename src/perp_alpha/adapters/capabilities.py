from __future__ import annotations

from dataclasses import dataclass

from perp_alpha.domain.enums import Venue


@dataclass(frozen=True)
class VenueCapabilities:
    venue: Venue
    post_only: bool
    modify: bool
    reduce_only: bool
    private_fills: bool
    trade_id: bool
    funding: bool
    mark: bool
    index: bool
    open_interest: bool
    liquidation: bool


class VenueCapabilityRegistry:
    def __init__(self, capabilities: list[VenueCapabilities] | None = None) -> None:
        self._items = {item.venue: item for item in (capabilities or self._defaults())}

    @staticmethod
    def _defaults() -> list[VenueCapabilities]:
        native = (True, True, True, True, True, True, True, True, True, True)
        return [
            VenueCapabilities(Venue.LIGHTER, *native),
            VenueCapabilities(Venue.BINANCE, *native),
            VenueCapabilities(Venue.HYPERLIQUID, *native),
        ]

    def get(self, venue: Venue) -> VenueCapabilities:
        try:
            return self._items[venue]
        except KeyError as exc:
            raise KeyError(f"capabilities not registered for {getattr(venue, 'value', venue)}") from exc

    def register(self, capabilities: VenueCapabilities) -> None:
        self._items[capabilities.venue] = capabilities
