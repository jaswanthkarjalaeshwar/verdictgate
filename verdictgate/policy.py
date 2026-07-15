from __future__ import annotations

import ast
import operator
from enum import Enum
from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel

TAXONOMY_PATH = Path(__file__).parent / "taxonomy.yaml"


class Verdict(str, Enum):
    ALLOW = "ALLOW"
    BLOCK = "BLOCK"
    ESCALATE = "ESCALATE"


class RiskProfile(BaseModel):
    reversibility: str
    data_sensitivity: str
    blast_radius: str
    spend_threshold_usd: Optional[float] = None


class TaxonomyRule(BaseModel):
    name: str
    condition: str
    verdict: Verdict


class Taxonomy(BaseModel):
    dimensions: dict
    rules: list[TaxonomyRule]
    default_verdict: Verdict


class PolicyDecision(BaseModel):
    verdict: Verdict
    matched_rule: str


def load_taxonomy(path: Path = TAXONOMY_PATH) -> Taxonomy:
    with open(path) as f:
        raw = yaml.safe_load(f)
    return Taxonomy.model_validate(raw)


class ConditionError(ValueError):
    """Raised when a taxonomy rule condition uses unsupported syntax."""


_COMPARISON_OPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
    ast.Is: operator.is_,
    ast.IsNot: operator.is_not,
}


def _eval_condition_node(node: ast.AST, context: dict):
    """Recursively evaluate one AST node against `context`.

    This never calls eval()/exec() -- it walks a whitelist of node types by
    hand, so any syntax outside that whitelist (function calls, attribute
    access, subscripting, etc.) raises ConditionError instead of running.
    taxonomy.yaml conditions could plausibly come from an untrusted source in
    a real deployment, so this stays deliberately small.
    """
    if isinstance(node, ast.Expression):
        return _eval_condition_node(node.body, context)
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            return all(_eval_condition_node(v, context) for v in node.values)
        if isinstance(node.op, ast.Or):
            return any(_eval_condition_node(v, context) for v in node.values)
        raise ConditionError(f"unsupported boolean operator: {ast.dump(node.op)}")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not _eval_condition_node(node.operand, context)
    if isinstance(node, ast.Compare):
        left = _eval_condition_node(node.left, context)
        for op, comparator in zip(node.ops, node.comparators):
            op_fn = _COMPARISON_OPS.get(type(op))
            if op_fn is None:
                raise ConditionError(f"unsupported comparison operator: {type(op).__name__}")
            right = _eval_condition_node(comparator, context)
            if not op_fn(left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.Name):
        if node.id not in context:
            raise ConditionError(f"unknown identifier in condition: {node.id}")
        return context[node.id]
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_eval_condition_node(el, context) for el in node.elts]
    raise ConditionError(f"unsupported expression: {type(node).__name__}")


def evaluate_condition(condition: str, context: dict) -> bool:
    """Safely evaluate a taxonomy rule condition string against `context`.

    Supports the small grammar taxonomy.yaml actually uses: ==, !=, <, <=, >,
    >=, in, not in, is, is not, not, and, or, names, string/number/None
    constants, and list literals.
    """
    tree = ast.parse(condition, mode="eval")
    return bool(_eval_condition_node(tree, context))


def evaluate_policy(risk_profile: RiskProfile, taxonomy: Taxonomy | None = None) -> PolicyDecision:
    """Evaluate a risk profile against the taxonomy's rules, in order.

    Returns the first matching rule's verdict and name. If no rule matches,
    returns the taxonomy's default_verdict with matched_rule="default_verdict".
    """
    taxonomy = taxonomy if taxonomy is not None else load_taxonomy()
    context = risk_profile.model_dump()
    for rule in taxonomy.rules:
        if evaluate_condition(rule.condition, context):
            return PolicyDecision(verdict=rule.verdict, matched_rule=rule.name)
    return PolicyDecision(verdict=taxonomy.default_verdict, matched_rule="default_verdict")
