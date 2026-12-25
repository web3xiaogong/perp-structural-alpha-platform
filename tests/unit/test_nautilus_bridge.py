import pytest

from perp_alpha.adapters.nautilus_bridge import NautilusExecutionAdapter, PinnedNautilusBridge
from perp_alpha.domain.enums import ExecutionStatus, Venue
from perp_alpha.domain.models import OrderIntent


def test_pinned_bridge_normalizes_event_and_maps_report():
    bridge = PinnedNautilusBridge(Venue.LIGHTER)
    snapshot = bridge.market_snapshot({"instrument_id": "BTC-PERP", "ts_event": 1000, "ts_init": 1001, "seq": 3, "bid_price": 99.0, "ask_price": 101.0, "bid_size": 2.0, "ask_size": 3.0})
    assert snapshot.canonical_symbol == "BTC-PERP"
    assert snapshot.source_health.status.value == "HEALTHY"
    order = bridge.as_venue_order({"order_id": "o1", "status": "FILLED", "filled_qty": 0.1, "price": 100.0, "trade_id": "t1"}, "c1")
    assert order.status is ExecutionStatus.FILLED
    assert order.venue_trade_id == "t1"


def test_pinned_bridge_is_fail_closed_by_default():
    bridge = PinnedNautilusBridge(Venue.LIGHTER)
    intent = OrderIntent("i", "s", None, Venue.LIGHTER, "BTC-PERP", "buy", 0.1, 100.0, True, False, "c1", 1000, 2000, "v1", "r1")
    with pytest.raises(PermissionError):
        bridge.submit(intent)


def test_nautilus_execution_adapter_maps_injected_client():
    class Client:
        def submit_order(self, _intent):
            return {"order_id": "o2", "status": "ACKNOWLEDGED"}

        def query_order(self, _client_order_id):
            return {"order_id": "o2", "status": "FILLED", "filled_qty": 0.1, "trade_id": "t2", "price": 100.0}

    bridge = PinnedNautilusBridge(Venue.LIGHTER, client=Client(), allow_submit=True)
    adapter = NautilusExecutionAdapter(bridge)
    intent = OrderIntent("i2", "s", None, Venue.LIGHTER, "BTC-PERP", "buy", 0.1, 100.0, True, False, "c2", 1000, 2000, "v1", "r1")
    assert adapter.submit(intent).status is ExecutionStatus.ACKNOWLEDGED
    assert adapter.query("c2").venue_trade_id == "t2"
