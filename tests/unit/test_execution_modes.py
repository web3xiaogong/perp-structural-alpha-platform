from perp_alpha.adapters.nautilus_bridge import NautilusReferenceStatus
from perp_alpha.config.loader import validate_config
from perp_alpha.config.models import Phase1Config
from perp_alpha.domain.enums import RuntimeMode, Venue
from perp_alpha.execution.canary import ControlledLiveCanary
from perp_alpha.execution.paper import PaperExecutionAdapter
from perp_alpha.domain.models import OrderIntent


def test_paper_adapter_fills_without_network():
    adapter = PaperExecutionAdapter(Venue.LIGHTER, fill_ratio=0.5, slippage_bps=1.0)
    intent = OrderIntent("i", "s", None, Venue.LIGHTER, "BTC-PERP", "buy", 1.0, 100.0, True, False, "c1", 1000, 2000, "v1", "r1")
    order = adapter.submit(intent)
    assert order.status.value == "PARTIAL"
    assert order.filled_qty == 0.5


def test_controlled_live_canary_requires_all_independent_gates():
    config = Phase1Config(
        runtime_mode=RuntimeMode.CONTROLLED_LIVE,
        live_execution_enabled=True,
        execution_enabled=True,
        execution_adapter="nautilus_pinned",
        controlled_live_ack=True,
        canary_id="btc-canary-1",
        max_order_notional=50.0,
        max_unhedged_notional=50.0,
    )
    assert validate_config(config) == []
    gate = ControlledLiveCanary(config)
    status = NautilusReferenceStatus("ref", "pin", "pin", True, "pinned")
    decision = gate.assess(reference=status, adapter_ready=True, reconciliation_ready=True, source_health_ok=True, circuit_breaker_clear=True)
    assert decision.armed is True
    gate.require_armed()
