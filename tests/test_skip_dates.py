"""Fecha de operación fijada a mano (`skip_dates`, `finmcp set-date`): protegida del sync."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from finmcp.db.models import Transaction
from finmcp.db.repo import upsert_transaction
from finmcp.mcp import server
from finmcp.providers.types import Transaction as ProviderTx


@pytest.fixture
def tools(monkeypatch, Session, session):
    monkeypatch.setattr(server, "SessionLocal", Session)
    return server


def test_set_transaction_date(tools, make_tx, session):
    tx = make_tx(401.0, type="credit", booked_at=datetime(2026, 4, 6, tzinfo=timezone.utc))

    r = tools.set_transaction_date(tx.id, "2025-12-11")

    assert r == {
        "id": tx.id,
        "operated_at": "2025-12-11",
        "booked_at": "2026-04-06",
        "skip_dates": True,
    }
    session.expire_all()
    got = session.get(Transaction, tx.id)
    assert got.operated_at.date().isoformat() == "2025-12-11"
    assert got.booked_at.date().isoformat() == "2026-04-06"  # la contable no se toca
    assert got.skip_dates is True


def test_set_transaction_date_off_restores_booked(tools, make_tx, session):
    tx = make_tx(401.0, type="credit", booked_at=datetime(2026, 4, 6, tzinfo=timezone.utc))
    tools.set_transaction_date(tx.id, "2025-12-11")
    session.expire_all()

    r = tools.set_transaction_date(tx.id, None)

    assert r["operated_at"] == r["booked_at"] == "2026-04-06"
    assert r["skip_dates"] is False
    session.expire_all()
    got = session.get(Transaction, tx.id)
    assert got.operated_at.date().isoformat() == "2026-04-06"
    assert got.skip_dates is False


def test_set_transaction_date_invalid_date_raises(tools, make_tx):
    tx = make_tx(10.0)
    with pytest.raises(ValueError):
        tools.set_transaction_date(tx.id, "11/12/2025")


def test_set_transaction_date_unknown_id_raises(tools):
    with pytest.raises(ValueError, match="nope"):
        tools.set_transaction_date("nope", "2025-12-11")


def test_upsert_keeps_manual_operated_at(tools, make_tx, session):
    booked = datetime(2026, 4, 6, tzinfo=timezone.utc)
    tx = make_tx(401.0, type="credit", booked_at=booked)
    tools.set_transaction_date(tx.id, "2025-12-11")
    session.expire_all()

    # Re-sync de la misma transacción con las fechas que da el banco.
    upsert_transaction(session, "acc1", ProviderTx(
        provider_id=tx.id, amount=401.0, currency="EUR", booked_at=booked,
        operated_at=datetime(2026, 4, 6, tzinfo=timezone.utc),
        description="x", type="credit"))
    session.commit()
    session.expire_all()
    got = session.get(Transaction, tx.id)
    assert got.operated_at.date().isoformat() == "2025-12-11"
    assert got.skip_dates is True


def test_upsert_updates_operated_at_without_override(session):
    booked = datetime(2026, 4, 6, tzinfo=timezone.utc)
    upsert_transaction(session, "acc1", ProviderTx(
        provider_id="p1", amount=10.0, currency="EUR", booked_at=booked,
        operated_at=datetime(2026, 4, 5, tzinfo=timezone.utc),
        description="x", type="debit"))
    session.commit()
    upsert_transaction(session, "acc1", ProviderTx(
        provider_id="p1", amount=10.0, currency="EUR", booked_at=booked,
        operated_at=datetime(2026, 4, 1, tzinfo=timezone.utc),
        description="x", type="debit"))
    session.commit()
    assert session.get(Transaction, "p1").operated_at.date().isoformat() == "2026-04-01"
