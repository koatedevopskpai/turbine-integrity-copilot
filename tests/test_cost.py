"""Dated prices, the request total, the cost cap and unpriced models."""

from __future__ import annotations

from datetime import date

from langgraph.checkpoint.memory import InMemorySaver

from turbine_integrity_copilot.agents.graph import Budgets, build_graph
from turbine_integrity_copilot.agents.schemas import Plan
from turbine_integrity_copilot.config import load_model_config
from turbine_integrity_copilot.cost import cost_usd
from turbine_integrity_copilot.llm.base import Reply

MILLION = 1_000_000


def test_the_price_in_force_on_the_day_is_used():
    before = cost_usd("gemini-3.8-flash", MILLION, MILLION, date(2026, 12, 31))
    after = cost_usd("gemini-3.8-flash", MILLION, MILLION, date(2027, 1, 1))
    assert (before, after) == (0.825 + 4.125, 1.65 + 8.25)
    assert cost_usd("gemini-3.8-flash-001", MILLION, 0, date(2027, 1, 1)) == 1.65


def test_a_model_without_a_price_is_not_counted_as_free():
    assert cost_usd("gemini-3.8-flash-image", 1, 1) is None
    assert cost_usd("unknown", 1, 1) is None


def test_every_vertex_generation_model_has_a_price_now_and_next_year():
    targets = load_model_config(load_env=False).targets
    models = {t.model for t in targets if t.provider == "vertex" and t.kind in ("text", "vision")}
    for day in (date(2026, 12, 29), date(2027, 1, 2)):
        assert all(cost_usd(m, 1, 1, day) is not None for m in models), models


class _Priced:
    def __init__(self, model: str) -> None:
        self.model = model

    def generate(self, role, system, prompt, schema):
        value = Plan(in_scope=True, needs_work_history=False, wants_work_order=False, hazards=[])
        return Reply(value, self.model, MILLION, 0)


def _ask(model: str, **budgets):
    graph = build_graph(_Priced(model), checkpointer=InMemorySaver(), budgets=Budgets(**budgets))
    return graph.invoke(
        {"question": "Ladder use?", "asset_id": None}, {"configurable": {"thread_id": model}}
    )


def test_the_cost_cap_stops_the_next_call():
    result = _ask("gemini-3.5-flash-lite", cost_usd=0.1, tokens=10 * MILLION)
    assert result["status"] == "failed" and result["cost_usd"] >= 0.1
    assert result["llm_calls"] == 1 and "BudgetExceeded" in result["reason"]


def test_unpriced_calls_are_counted():
    result = _ask("scripted", tokens=MILLION)
    assert result["cost_usd"] == 0 and result["unpriced_calls"] >= 1
