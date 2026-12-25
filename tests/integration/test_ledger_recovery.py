from perp_alpha.domain.enums import HealthStatus, Venue
from perp_alpha.domain.models import FillReceipt, SourceHealth
from perp_alpha.execution.adapter import InMemoryExecutionAdapter
from perp_alpha.execution.coordinator import ExecutionCoordinator
from perp_alpha.ledger.repository import LedgerRepository
from perp_alpha.risk.gate import RiskGate


def test_duplicate_fill_does_not_create_duplicate_hedge(tmp_path):
    ledger = LedgerRepository(tmp_path / "ledger.sqlite3")
    maker = InMemoryExecutionAdapter(Venue.LIGHTER)
    hedge = InMemoryExecutionAdapter(Venue.BINANCE, auto_fill=True)
    coordinator = ExecutionCoordinator(ledger, RiskGate(), maker, hedge)
    fill = FillReceipt("fill-1", Venue.LIGHTER, "trade-1", "order-1", "client-1", "BTC-PERP", "buy", 100.0, 1.0, 0.0, 1000, 1000, "maker", "hash")
    health = SourceHealth(HealthStatus.HEALTHY, 1000, 1000)
    first = coordinator.handle_maker_fill(fill, 1000, health)
    second = coordinator.handle_maker_fill(fill, 1001, health)
    assert first is not None
    assert second is None
    assert ledger.counts()["hedge_intents"] == 1
    assert ledger.counts()["hedge_receipts"] == 1
    ledger.close()


def test_unknown_hedge_is_not_blindly_retried_and_survives_restart(tmp_path):
    path = tmp_path / "ledger.sqlite3"
    ledger = LedgerRepository(path)
    coordinator = ExecutionCoordinator(ledger, RiskGate(), InMemoryExecutionAdapter(Venue.LIGHTER), InMemoryExecutionAdapter(Venue.BINANCE, unknown_submit=True))
    fill = FillReceipt("fill-2", Venue.LIGHTER, "trade-2", "order-2", "client-2", "BTC-PERP", "buy", 100.0, 1.0, 0.0, 1000, 1000, "maker", "hash2")
    health = SourceHealth(HealthStatus.HEALTHY, 1000, 1000)
    coordinator.handle_maker_fill(fill, 1000, health)
    assert ledger.counts()["hedge_receipts"] == 1
    assert ledger.unresolved_hedges()[0]["status"] == "UNKNOWN"
    ledger.close()
    reopened = LedgerRepository(path)
    assert len(reopened.unresolved_hedges()) == 1
    reopened.close()

