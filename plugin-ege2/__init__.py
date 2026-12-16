"""hermes-ege2 — EGE-2 Epistemic Growth Engine as Hermes Agent tools.

Wiring goes only through the public plugin API (``ctx.register_tool``).
All tools are local and deterministic: the vendored EGE-2 quantum epistemic
core (``ege2_quantum.py``, Python 3.9+ stdlib only) runs offline, makes no
network calls and reads no credentials.
"""

from __future__ import annotations

from . import tools as _t

TOOLSET = "ege2"

_TOOLS = (
    ("ege2_evaluate_claim",   _t.EVALUATE_CLAIM_SCHEMA,   _t.handle_evaluate_claim,   "⚖️"),
    ("ege2_sycophancy_scan", _t.SYCOPHANCY_SCAN_SCHEMA,  _t.handle_sycophancy_scan,  "🛡️"),
    ("ege2_graph_query",      _t.GRAPH_QUERY_SCHEMA,      _t.handle_graph_query,      "⚛️"),
)


def register(ctx) -> None:
    """Plugin entry point — called by the Hermes plugin loader."""
    for name, schema, handler, emoji in _TOOLS:
        ctx.register_tool(
            name=name, toolset=TOOLSET, schema=schema, handler=handler, emoji=emoji
        )


__all__ = ["register"]
