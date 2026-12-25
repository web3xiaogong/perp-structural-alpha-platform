from __future__ import annotations

from dataclasses import dataclass

from perp_alpha.domain.enums import Venue
from perp_alpha.domain.ids import CANONICAL_BTC_PERP

CANONICAL_SYMBOL = CANONICAL_BTC_PERP


@dataclass(frozen=True)
class VenueSymbolMap:
    canonical: str
    venue: Venue
    symbol: str


_MAPPINGS = {
    (Venue.BINANCE, CANONICAL_BTC_PERP): "BTCUSDT",
    (Venue.LIGHTER, CANONICAL_BTC_PERP): "BTC-PERP",
    (Venue.HYPERLIQUID, CANONICAL_BTC_PERP): "BTC",
}


def canonicalize(venue: Venue, symbol: str) -> str:
    normalized = symbol.upper().replace("/", "").replace("_", "").replace("-", "")
    if normalized in {"BTC", "BTCPERP", "BTCUSDT", "BTCUSDTPERP"}:
        return CANONICAL_BTC_PERP
    raise ValueError(f"unsupported {venue.value} symbol: {symbol}")


def venue_symbol(venue: Venue, canonical: str) -> VenueSymbolMap:
    try:
        return VenueSymbolMap(canonical, venue, _MAPPINGS[(venue, canonical)])
    except KeyError as exc:
        raise ValueError(f"no mapping for {venue.value}/{canonical}") from exc

