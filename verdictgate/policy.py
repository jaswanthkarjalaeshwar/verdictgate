from __future__ import annotations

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


def load_taxonomy(path: Path = TAXONOMY_PATH) -> Taxonomy:
    with open(path) as f:
        raw = yaml.safe_load(f)
    return Taxonomy.model_validate(raw)


def evaluate_policy(risk_profile: RiskProfile) -> Verdict:
    """Rule-evaluation stub. Real implementation lands in Phase 4."""
    return Verdict.ALLOW
