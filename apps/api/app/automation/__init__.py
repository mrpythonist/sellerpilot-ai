"""Automation and decision engine (v1.1).

Workflows delegate steps to the Phase 4 agent engine and reuse the
Phase 3 deterministic intelligence modules. Profit and financial impact
always come from the deterministic profit module, never from an LLM.
State changes only happen after a human approval and a permission check.
"""

from .decisions import build_decision, confidence_from_evidence
from .events import process_event, record_event
from .rules import evaluate_condition, match_rules
from .workflows import WORKFLOWS, execute_approved_workflow_action, run_workflow, verify_workflow

__all__ = [
    "WORKFLOWS",
    "build_decision",
    "confidence_from_evidence",
    "evaluate_condition",
    "execute_approved_workflow_action",
    "match_rules",
    "process_event",
    "record_event",
    "run_workflow",
    "verify_workflow",
]
