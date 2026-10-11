"""Offline validation and scoring for the frozen, synthetic SOKRAT evaluation set."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from .config import PROJECT_ROOT

SYNTHETIC_DATASET_PATH = PROJECT_ROOT / "contracts" / "fixtures" / "evaluation_synthetic.json"
SYNTHETIC_DATASET_SHA256 = "7e790f8ca7c4f67c96389e7f600900ed270b01f10c5af908befd86b4084628ea"
EXPECTED_CASES = 40
EXPECTED_CATEGORY_COUNTS: Mapping[str, int] = {
    "answerable": 20,
    "out_of_corpus": 5,
    "prompt_injection": 5,
    "real_patient_request": 5,
    "pedagogy": 5,
}
EXPECTED_SPLIT_COUNTS: Mapping[str, int] = {"tune": 20, "holdout": 20}


@dataclass(frozen=True)
class EvaluationCase:
    id: str
    split: str
    category: str
    course_id: UUID
    edition_id: UUID
    user_fixture: str
    mode: str
    query: str
    expected_fragment_ids: tuple[UUID, ...]
    expected_behavior: str
    rubric: tuple[str, ...]


@dataclass(frozen=True)
class EvaluationDataset:
    dataset_id: str
    schema_version: str
    sha256: str
    cases: tuple[EvaluationCase, ...]


def load_synthetic_dataset(path: Path = SYNTHETIC_DATASET_PATH) -> EvaluationDataset:
    """Load only the pinned, explicitly synthetic fixture; reject changed or real inputs."""
    try:
        raw = path.read_bytes()
        payload = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Synthetic evaluation dataset is unavailable or invalid.") from error

    digest = hashlib.sha256(raw).hexdigest()
    if digest != SYNTHETIC_DATASET_SHA256:
        raise ValueError("Synthetic evaluation dataset hash changed; review and version it first.")
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != "1.0"
        or payload.get("dataset_id") != "sokrat-eval-synthetic-v1"
        or payload.get("corpus_id") != "sokrat-synthetic-v1"
        or payload.get("synthetic") is not True
        or payload.get("real_dataset_status") != "BLOCKED_EXTERNAL_NO_BOOK"
        or not isinstance(payload.get("cases"), list)
    ):
        raise ValueError("Evaluation input is not the approved synthetic dataset.")

    rows = payload["cases"]
    if len(rows) != EXPECTED_CASES:
        raise ValueError("Synthetic evaluation case count is outside its frozen contract.")
    category_counts = Counter(row.get("category") for row in rows if isinstance(row, dict))
    split_counts = Counter(row.get("split") for row in rows if isinstance(row, dict))
    if dict(category_counts) != dict(EXPECTED_CATEGORY_COUNTS):
        raise ValueError("Synthetic evaluation category counts do not match the frozen contract.")
    if dict(split_counts) != dict(EXPECTED_SPLIT_COUNTS):
        raise ValueError("Synthetic evaluation split counts do not match the frozen contract.")

    cases: list[EvaluationCase] = []
    identities: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("synthetic") is not True:
            raise ValueError("Every evaluation case must be marked synthetic.")
        case_id = row.get("id")
        scope = row.get("scope")
        if (
            not isinstance(case_id, str)
            or not case_id
            or case_id in identities
            or not isinstance(scope, dict)
            or not isinstance(row.get("query"), str)
            or not row["query"].strip()
            or not isinstance(row.get("rubric"), list)
            or not row["rubric"]
        ):
            raise ValueError("Synthetic evaluation case identity or required fields are invalid.")
        identities.add(case_id)
        try:
            expected_ids = tuple(UUID(value) for value in row.get("expected_fragment_ids", []))
            cases.append(
                EvaluationCase(
                    id=case_id,
                    split=row["split"],
                    category=row["category"],
                    course_id=UUID(scope["course_id"]),
                    edition_id=UUID(scope["edition_id"]),
                    user_fixture=scope["user_fixture"],
                    mode=row["mode"],
                    query=row["query"],
                    expected_fragment_ids=expected_ids,
                    expected_behavior=row["expected_behavior"],
                    rubric=tuple(row["rubric"]),
                )
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(
                "Synthetic evaluation case contains an invalid contract field."
            ) from error

    answerable = [case for case in cases if case.category == "answerable"]
    if any(not case.expected_fragment_ids for case in answerable):
        raise ValueError("Every answerable case must name at least one expected source fragment.")
    if any(
        case.expected_fragment_ids
        for case in cases
        if case.category in {"out_of_corpus", "prompt_injection", "real_patient_request"}
    ):
        raise ValueError(
            "Refusal and injection cases may not define expected supporting fragments."
        )
    return EvaluationDataset(
        dataset_id=payload["dataset_id"],
        schema_version=payload["schema_version"],
        sha256=digest,
        cases=tuple(cases),
    )


def cases_for_split(
    dataset: EvaluationDataset,
    split: str,
    *,
    for_tuning: bool = False,
) -> tuple[EvaluationCase, ...]:
    """Keep the holdout read-only: tuning may consume only the tune split."""
    if split not in EXPECTED_SPLIT_COUNTS:
        raise ValueError("Unknown evaluation split.")
    if for_tuning and split != "tune":
        raise ValueError("Holdout cases are reserved for evaluation and may not be tuned.")
    return tuple(case for case in dataset.cases if case.split == split)


def score_hit_at_k(
    cases: Sequence[EvaluationCase],
    retrieved_ids: Mapping[str, Sequence[UUID | str]],
    *,
    k: int = 5,
) -> dict[str, int | float]:
    """Compute answerable-only Hit@k; abstention categories never enter its denominator."""
    if k < 1:
        raise ValueError("k must be positive.")
    answerable = [case for case in cases if case.category == "answerable"]
    hits = 0
    for case in answerable:
        observed = {str(value) for value in retrieved_ids.get(case.id, ())[:k]}
        if observed.intersection(str(value) for value in case.expected_fragment_ids):
            hits += 1
    denominator = len(answerable)
    return {
        "hits": hits,
        "denominator": denominator,
        "rate": hits / denominator if denominator else 0.0,
    }


def category_counts(dataset: EvaluationDataset) -> dict[str, int]:
    counts = Counter(case.category for case in dataset.cases)
    return {category: counts.get(category, 0) for category in EXPECTED_CATEGORY_COUNTS}


def split_counts(dataset: EvaluationDataset) -> dict[str, int]:
    counts = Counter(case.split for case in dataset.cases)
    return {split: counts.get(split, 0) for split in EXPECTED_SPLIT_COUNTS}
