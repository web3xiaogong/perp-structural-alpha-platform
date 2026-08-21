import pytest

from perp_alpha.adapters.capabilities import VenueCapabilities, VenueCapabilityRegistry
from perp_alpha.domain.enums import Venue


def test_native_capability_registry_is_explicit():
    registry = VenueCapabilityRegistry()
    assert registry.get(Venue.LIGHTER).private_fills is True
    with pytest.raises(KeyError):
        registry.get("extended")  # type: ignore[arg-type]


def test_custom_capability_can_be_registered():
    registry = VenueCapabilityRegistry([])
    registry.register(VenueCapabilities(Venue.LIGHTER, True, False, True, True, True, True, True, True, False, False))
    assert registry.get(Venue.LIGHTER).modify is False
