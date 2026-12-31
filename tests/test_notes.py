"""Notas libres en los movimientos (`finmcp note`): columna `note`, tool y lectura en el Diario."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from finmcp.analytics import ledger
from finmcp.db.models import Transaction
from finmcp.db.repo import upsert_transaction
from finmcp.mcp import server
from finmcp.providers.types import Transaction as ProviderTx


@pytest.fixture
def tools(monkeypatch, Session, session):
    monkeypatch.setattr(server, "SessionLocal", Session)
    return server


def test_set_transaction_note(tools, make_tx, session):
    tx = make_tx(10.0, description="Pago en BAR")

    r = tools.set_transaction_note(tx.id, "  cena con Berta  ")

    assert r == {"id": tx.id, "note": "cena con Berta"}
    session.expire_all()
    assert session.get(Transaction, tx.id).note == "cena con Berta"


def test_clear_transaction_note(tools, make_tx, session):
    tx = make_tx(10.0)
    tools.set_transaction_note(tx.id, "nota")
    session.expire_all()

    assert tools.set_transaction_note(tx.id, None)["note"] is None
    session.expire_all()
    assert session.get(Transaction, tx.id).note is None

    tools.set_transaction_note(tx.id, "otra")
    assert tools.set_transaction_note(tx.id, "   ")["note"] is None  # vacía también quita


def test_set_transaction_note_unknown_id_raises(tools):
    with pytest.raises(ValueError, match="nope"):
        tools.set_transaction_note("nope", "x")


def test_upsert_keeps_note(tools, make_tx, session):
    booked = datetime(2026, 4, 6, tzinfo=timezone.utc)
    tx = make_tx(10.0, description="Pago")
    tools.set_transaction_note(tx.id, "la nota")
    session.expire_all()

    upsert_transaction(session, "acc1", ProviderTx(
        provider_id=tx.id, amount=10.0, currency="EUR", booked_at=booked,
        operated_at=booked, description="Pago", type="debit"))
    session.commit()
    session.expire_all()
    assert session.get(Transaction, tx.id).note == "la nota"


def test_ledger_row_and_text_search_include_note(make_tx, session):
    make_tx(10.0, description="Pago en BAR", note="era el cumpleaños de Jorge")
    make_tx(20.0, description="Pago en OTRO")

    page = ledger.movements(session, account="acc1")
    notes = {r["description"]: r["note"] for r in page["transactions"]}
    assert notes == {"Pago en BAR": "era el cumpleaños de Jorge", "Pago en OTRO": None}

    found = ledger.movements(session, account="acc1", text="cumpleaños")
    assert [r["description"] for r in found["transactions"]] == ["Pago en BAR"]


def test_movement_detail_includes_note(make_tx, session):
    tx = make_tx(10.0, description="Pago", note="ojo con esto")
    detail = ledger.movement(session, tx.id)
    assert detail["note"] == "ojo con esto"
