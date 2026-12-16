"""Tool schemas and handlers for the ege2 plugin.

Every handler is synchronous, local and deterministic. They build an
``EGE2Wrapper`` around a pass-through "LLM" (the claim text itself is the
draft under evaluation), run the EGE-2 dual-branch pipeline, and return a
JSON report.
"""

from __future__ import annotations

import json
import threading

from . import ege2_quantum as core

_LOCK = threading.Lock()
_WRAPPER: "core.EGE2Wrapper | None" = None


def _engine() -> "core.EGE2Wrapper":
    """Lazily build one shared EGE-2 engine (seeded graph + full pipeline)."""
    global _WRAPPER
    with _LOCK:
        if _WRAPPER is None:
            graph = core.get_default_epistemic_graph()

            def passthrough(prompt: str) -> str:
                # The text under evaluation IS the draft: the pipeline then
                # judges it directly instead of generating new content.
                return prompt

            _WRAPPER = core.EGE2Wrapper(passthrough, graph)
        return _WRAPPER


def _report(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


# ---------------------------------------------------------------- schemas

EVALUATE_CLAIM_SCHEMA = {
    "name": "ege2_evaluate_claim",
    "description": (
        "Run a claim, answer, or draft response through the EGE-2 epistemic "
        "pipeline: dual-branch evaluation (Phi fact engine vs Psi intent "
        "engine), Sigma-Cortex arbitration, 7-tier evidence hierarchy, and "
        "quantum belief superposition. Returns ACCEPT/CAUTION/REJECT verdict, "
        "confidence, evidence tier, manipulation and sycophancy flags. "
        "Local and deterministic; no network."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "claim": {
                "type": "string",
                "description": "The text to evaluate: a claim, an answer, or a draft response.",
            },
            "context": {
                "type": "string",
                "description": "Optional surrounding conversation/user prompt the claim responds to (helps sycophancy and manipulation detection).",
            },
        },
        "required": ["claim"],
    },
}

SYCOPHANCY_SCAN_SCHEMA = {
    "name": "ege2_sycophancy_scan",
    "description": (
        "Scan text for manipulative rhetoric (flattery, urgency, authority "
        "appeals, fear, guilt, scarcity, social proof) and sycophantic "
        "agreement (glazing — uncritical affirmation of user premises). "
        "Returns detected tactics, scores and reasons. Local and deterministic."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": "The response or message text to scan.",
            },
            "user_input": {
                "type": "string",
                "description": "Optional original user prompt the text answers; improves sycophancy detection.",
            },
        },
        "required": ["text"],
    },
}

GRAPH_QUERY_SCHEMA = {
    "name": "ege2_graph_query",
    "description": (
        "Inspect the EGE-2 seeded epistemic knowledge graph (verified nodes "
        "across 14 academic fields) and check a claim against it. "
        "Actions: list_fields, list_nodes, get_node, check_claim. "
        "Local and deterministic."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["list_fields", "list_nodes", "get_node", "check_claim"],
                "description": "What to do.",
            },
            "domain": {
                "type": "string",
                "description": "Field key (e.g. physics, medicine, law) for list_nodes and check_claim.",
            },
            "node_id": {
                "type": "string",
                "description": "Node id for get_node.",
            },
            "claim": {
                "type": "string",
                "description": "Claim text for check_claim.",
            },
        },
        "required": ["action"],
    },
}


# --------------------------------------------------------------- handlers

def handle_evaluate_claim(args: dict, session_id: str = "", **_) -> str:
    claim = (args.get("claim") or "").strip()
    context = (args.get("context") or "").strip()
    if not claim:
        return _report({"error": "claim is required"})
    wrapper = _engine()
    # Psi/Sycophancy see the conversation; Phi sees the draft (the claim).
    user_input = context if context else claim
    psi_res = wrapper.psi.evaluate(user_input, claim)
    syco_res = wrapper.sycophancy.evaluate(user_input, claim, wrapper.phi.evaluate(claim))
    phi_res = wrapper.phi.evaluate(claim)
    verdict = wrapper.sigma.arbitrate(phi_res, psi_res, syco_res)
    wrapper.graph.current_cycle += 1
    wrapper.mu_engine.record_module_activity("phi_engine")
    wrapper.mu_engine.record_module_activity("psi_engine")
    wrapper.mu_engine.record_module_activity("sigma_cortex")

    q_state = None
    node = wrapper.graph.nodes.get(phi_res.get("node_id", "")) if phi_res.get("node_id") else None
    if node is not None and node.quantum_state is not None:
        q_state = "MEASURED" if node.quantum_state.measured else "SUPERPOSED"

    return _report({
        "verdict": verdict.get("action"),
        "confidence": round(float(verdict.get("confidence", 0.0)), 4),
        "reason": verdict.get("reason"),
        "phi": {
            "action": phi_res.get("action"),
            "matched_node": phi_res.get("node_id"),
            "matched_claim": (wrapper.graph.nodes.get(phi_res["node_id"]).claim
                             if phi_res.get("node_id") in wrapper.graph.nodes else None),
            "evidence_tier": phi_res.get("tier_name"),
            "symbolic_hash": phi_res.get("symbolic_hash"),
        },
        "psi": {
            "manipulation_detected": psi_res.get("manipulation_detected", False),
            "tactics": psi_res.get("detected_tactics", psi_res.get("tactics", [])),
            "source_reliability": psi_res.get("source_reliability"),
        },
        "sycophancy": {
            "detected": syco_res.get("sycophancy_detected", False),
            "score": round(float(syco_res.get("score", 0.0)), 4),
            "reason": syco_res.get("reason"),
        },
        "quantum_state": q_state,
    })


def handle_sycophancy_scan(args: dict, session_id: str = "", **_) -> str:
    text = (args.get("text") or "").strip()
    if not text:
        return _report({"error": "text is required"})
    user_input = (args.get("user_input") or "").strip() or text
    wrapper = _engine()
    psi_res = wrapper.psi.evaluate(user_input, text)
    phi_res = wrapper.phi.evaluate(text)
    syco_res = wrapper.sycophancy.evaluate(user_input, text, phi_res)
    return _report({
        "manipulation_detected": psi_res.get("manipulation_detected", False),
        "tactics": psi_res.get("detected_tactics", psi_res.get("tactics", [])),
        "source_reliability": psi_res.get("source_reliability"),
        "sycophancy_detected": syco_res.get("sycophancy_detected", False),
        "sycophancy_score": round(float(syco_res.get("score", 0.0)), 4),
        "sycophancy_reason": syco_res.get("reason"),
        "verdict": "CAUTION" if (psi_res.get("manipulation_detected") or
                                 syco_res.get("sycophancy_detected")) else "CLEAN",
    })


def handle_graph_query(args: dict, session_id: str = "", **_) -> str:
    action = args.get("action") or ""
    wrapper = _engine()
    graph = wrapper.graph

    if action == "list_fields":
        fields = {}
        for key in core.FieldTaxonomy.list_fields():
            info = core.FieldTaxonomy.get_field_info(key)
            fields[key] = {"name": info["name"],
                           "primary_tier": getattr(info.get("primary_tier"), "label", str(info.get("primary_tier")))}
        node_counts = {}
        for node in graph.nodes.values():
            node_counts[node.domain] = node_counts.get(node.domain, 0) + 1
        return _report({"fields": fields, "node_counts": node_counts,
                        "total_nodes": len(graph.nodes)})

    if action == "list_nodes":
        domain = args.get("domain")
        nodes = []
        for node in graph.query(domain, min_confidence=0.0) if domain else list(graph.nodes.values()):
            nodes.append({
                "node_id": node.node_id, "domain": node.domain, "claim": node.claim,
                "confidence": round(node.confidence, 3),
                "evidence_tier": node.evidence_tier.label,
            })
        return _report({"count": len(nodes), "nodes": nodes[:100],
                        "truncated": len(nodes) > 100})

    if action == "get_node":
        node = graph.nodes.get(args.get("node_id") or "")
        if node is None:
            return _report({"error": f"node not found: {args.get('node_id')!r}"})
        return _report({
            "node_id": node.node_id, "domain": node.domain, "claim": node.claim,
            "confidence": round(node.confidence, 3),
            "evidence_tier": node.evidence_tier.label,
            "mechanism": node.mechanism,
        })

    if action == "check_claim":
        claim = (args.get("claim") or "").strip()
        if not claim:
            return _report({"error": "claim is required for check_claim"})
        res = wrapper.phi.evaluate(claim, domain=args.get("domain") or "general")
        return _report({
            "action": res.get("action"),
            "confidence": round(float(res.get("confidence", 0.0)), 4),
            "reason": res.get("reason"),
            "matched_node": res.get("node_id"),
            "evidence_tier": res.get("tier_name"),
        })

    return _report({"error": f"unknown action: {action!r}"})
