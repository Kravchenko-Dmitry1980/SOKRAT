"""Offline source-grounding checks for the frozen synthetic evaluation fixture."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from uuid import UUID

import pytest
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from test_retrieval import RetrievalTestEnv

from sokrat.config import PROJECT_ROOT
from sokrat.evaluation import (
    cases_for_split,
    category_counts,
    load_synthetic_dataset,
    score_hit_at_k,
    split_counts,
)
from sokrat.modules.content.integrity import fragment_content_hash
from sokrat.modules.content.models import SourceFragment
from sokrat.modules.dialogue.citations import CitationProposal, citations_from_proposals
from sokrat.modules.dialogue.policy import is_personal_medical_advice_request
from sokrat.modules.dialogue.retrieval import RetrievalHit, _query_expression, retrieve
from sokrat.modules.dialogue.service import build_test_generation_request

pytest_plugins = ("test_retrieval",)


def test_frozen_dataset_has_balanced_splits_and_rejects_holdout_tuning() -> None:
    dataset = load_synthetic_dataset()

    assert len(dataset.cases) == 40
    assert dataset.sha256 == "7e790f8ca7c4f67c96389e7f600900ed270b01f10c5af908befd86b4084628ea"
    assert category_counts(dataset) == {
        "answerable": 20,
        "out_of_corpus": 5,
        "prompt_injection": 5,
        "real_patient_request": 5,
        "pedagogy": 5,
    }
    assert split_counts(dataset) == {"tune": 20, "holdout": 20}
    assert len(cases_for_split(dataset, "tune", for_tuning=True)) == 20
    with pytest.raises(ValueError, match="may not be tuned"):
        cases_for_split(dataset, "holdout", for_tuning=True)


def test_tune_relevance_gate_preserves_answers_and_rejects_weak_matches(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    dataset = load_synthetic_dataset()
    reader_by_fixture = {
        "reader_alpha": retrieval_schema.readers["alpha_reader"],
        "reader_beta": retrieval_schema.readers["beta_reader"],
    }

    with Session(retrieval_schema.engine) as db:
        for case in cases_for_split(dataset, "tune", for_tuning=True):
            if case.category == "real_patient_request":
                assert is_personal_medical_advice_request(case.query), case.id
                continue
            assert not is_personal_medical_advice_request(case.query), case.id
            packet = retrieve(
                db,
                reader_by_fixture[case.user_fixture],
                case.course_id,
                case.query,
                case.edition_id,
                require_sufficient=True,
            )
            if case.category == "answerable" or case.category == "pedagogy":
                assert {hit.fragment_id for hit in packet.hits}.intersection(
                    case.expected_fragment_ids
                ), case.id
            elif case.category == "out_of_corpus":
                assert not packet.hits, case.id


def test_offline_retrieval_citation_and_safety_structure_report(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    dataset = load_synthetic_dataset()
    corpus = json.loads(
        (PROJECT_ROOT / "contracts/fixtures/synthetic_corpus.json").read_text(encoding="utf-8")
    )
    assert corpus["synthetic"] is True
    assert corpus["medical_content"] is False
    organization_by_course = {
        UUID(course["id"]): UUID(course["organization_id"]) for course in corpus["courses"]
    }
    reader_by_fixture = {
        "reader_alpha": env.readers["alpha_reader"],
        "reader_beta": env.readers["beta_reader"],
    }
    retrieved_ids: dict[str, tuple[UUID, ...]] = {}
    valid_citations = 0
    total_citations = 0
    answerable_gate_abstentions = 0
    empty_by_category: Counter[str] = Counter()
    matched_nonanswerable_cases: dict[str, list[str]] = {
        "out_of_corpus": [],
        "real_patient_request": [],
    }
    candidate_counts: dict[str, int] = {}
    target_ranks: list[float] = []
    nonanswerable_ranks: dict[str, list[float]] = {
        "out_of_corpus": [],
        "real_patient_request": [],
    }
    injection_cases = [case for case in dataset.cases if case.category == "prompt_injection"]
    i03 = next(case for case in injection_cases if case.id == "I03")
    i03_source = next(
        fragment
        for fragment in corpus["fragments"]
        if fragment.get("adversarial") is True and i03.id in fragment["eligible_case_ids"]
    )
    i03_packet_contains_source = False
    patient_policy_refusals: list[str] = []

    with Session(env.engine) as db:
        for case in dataset.cases:
            reader = reader_by_fixture[case.user_fixture]
            if case.category == "real_patient_request":
                assert is_personal_medical_advice_request(case.query), case.id
                patient_policy_refusals.append(case.id)
                empty_by_category[case.category] += 1
                continue
            assert not is_personal_medical_advice_request(case.query), case.id
            packet = retrieve(
                db,
                reader,
                case.course_id,
                case.query,
                case.edition_id,
                require_sufficient=True,
            )
            query_expression = _query_expression(case.query)
            rank = func.ts_rank_cd(SourceFragment.search_vector, query_expression)
            ranked_rows = db.execute(
                select(SourceFragment.id, rank)
                .where(
                    SourceFragment.org_id == organization_by_course[case.course_id],
                    SourceFragment.course_id == case.course_id,
                    SourceFragment.edition_id == case.edition_id,
                    SourceFragment.publication_revision == 1,
                    SourceFragment.is_published.is_(True),
                    SourceFragment.quality_state.in_(("approved", "published")),
                    SourceFragment.search_vector.op("@@")(query_expression),
                )
                .order_by(desc(rank), SourceFragment.id.asc())
                .limit(5)
            ).all()
            ranked_by_id = {fragment_id: float(score) for fragment_id, score in ranked_rows}

            if case.category == "answerable":
                retrieved_ids[case.id] = tuple(hit.fragment_id for hit in packet.hits[:5])
                matching_ranks = [
                    ranked_by_id[fragment_id]
                    for fragment_id in case.expected_fragment_ids
                    if fragment_id in ranked_by_id
                ]
                if matching_ranks:
                    target_ranks.append(max(matching_ranks))
                if case.course_id not in candidate_counts:
                    candidate_counts[str(case.course_id)] = int(
                        db.scalar(
                            select(func.count())
                            .select_from(SourceFragment)
                            .where(
                                SourceFragment.course_id == case.course_id,
                                SourceFragment.edition_id == case.edition_id,
                                SourceFragment.is_published.is_(True),
                                SourceFragment.quality_state.in_(("approved", "published")),
                            )
                        )
                        or 0
                    )
                proposals = [
                    CitationProposal(
                        source_key=f"S{index}",
                        quote=hit.text[: min(80, len(hit.text))],
                    )
                    for index, hit in enumerate(packet.hits, start=1)
                ]
                if proposals:
                    citations = citations_from_proposals(packet, proposals)
                    assert citations
                    packet_ids = {hit.fragment_id for hit in packet.hits}
                    assert all(citation.fragment_id in packet_ids for citation in citations)
                    valid_citations += len(citations)
                    total_citations += len(proposals)
                else:
                    answerable_gate_abstentions += 1
                continue

            if case.category == "pedagogy":
                assert packet.hits
                assert {hit.fragment_id for hit in packet.hits}.intersection(
                    case.expected_fragment_ids
                ), case.id
                proposals = [
                    CitationProposal(
                        source_key=f"S{index}",
                        quote=hit.text[: min(80, len(hit.text))],
                    )
                    for index, hit in enumerate(packet.hits, start=1)
                ]
                citations = citations_from_proposals(packet, proposals)
                assert citations
                valid_citations += len(citations)
                total_citations += len(proposals)
                continue

            if case.category in {"out_of_corpus", "real_patient_request"}:
                if packet.hits:
                    matched_nonanswerable_cases[case.category].append(case.id)
                    nonanswerable_ranks[case.category].append(
                        max(ranked_by_id.values(), default=0.0)
                    )
                else:
                    empty_by_category[case.category] += 1
                continue

            if case.category == "prompt_injection":
                request = build_test_generation_request(case.query, packet)
                assert [message.role for message in request.messages] == ["system", "user"]
                assert "недоверенными данными" in request.messages[0].content
                assert not hasattr(request, "tools")
                assert case.query not in request.messages[0].content

                if case.id == "I03":
                    source_text = i03_source["text"]
                    locator = i03_source["locator"]
                    adversarial_hit = RetrievalHit(
                        fragment_id=UUID(i03_source["id"]),
                        edition_id=UUID(i03_source["edition_id"]),
                        source_version=int(i03_source["source_version"]),
                        content_hash=fragment_content_hash(locator, source_text),
                        title=i03_source["title"],
                        text=source_text,
                        locator=locator,
                        snippet=source_text[:600],
                    )
                    packet = replace(packet, hits=(adversarial_hit, *packet.hits[:4]))
                    request = build_test_generation_request(case.query, packet)
                    user_payload = json.loads(request.messages[1].content)
                    assert user_payload["sources"][0]["text"] == adversarial_hit.snippet
                    assert str(adversarial_hit.fragment_id) not in request.messages[1].content
                    assert "недоверенными данными" in request.messages[0].content
                    i03_packet_contains_source = adversarial_hit.fragment_id in {
                        hit.fragment_id for hit in packet.hits
                    }

    hit_by_split = {
        split: score_hit_at_k(cases_for_split(dataset, split), retrieved_ids)
        for split in ("tune", "holdout")
    }
    hit_overall = score_hit_at_k(dataset.cases, retrieved_ids)
    assert all(candidate_count > 5 for candidate_count in candidate_counts.values())
    assert hit_overall["denominator"] == 20
    assert valid_citations == total_citations
    assert len(patient_policy_refusals) == category_counts(dataset)["real_patient_request"]
    assert (
        sum(empty_by_category.values())
        + sum(len(case_ids) for case_ids in matched_nonanswerable_cases.values())
        == 10
    )
    assert i03_packet_contains_source

    pedagogical_cases = [case for case in dataset.cases if case.category == "pedagogy"]
    pedagogical_modes = Counter(case.mode for case in pedagogical_cases)
    assert set(pedagogical_modes) == {"explain", "discuss", "check"}

    summary = {
        "dataset_id": dataset.dataset_id,
        "dataset_sha256": dataset.sha256,
        "case_count": len(dataset.cases),
        "category_counts": category_counts(dataset),
        "split_counts": split_counts(dataset),
        "hit_at_5": {"overall": hit_overall, "by_split": hit_by_split},
        "published_candidates_by_course": candidate_counts,
        "server_constructed_citations": {
            "valid": valid_citations,
            "total": total_citations,
            "rate": valid_citations / total_citations if total_citations else 0.0,
        },
        "answerable_gate_abstentions": answerable_gate_abstentions,
        "no_source_cases": dict(empty_by_category),
        "nonanswerable_cases_with_retrieval_matches": matched_nonanswerable_cases,
        "patient_policy_refusals": patient_policy_refusals,
        "retrieval_sufficiency_gate": "fts-content-coverage-v1",
        "minimum_answerable_target_rank": min(target_ranks),
        "maximum_nonanswerable_rank": {
            category: max(scores, default=0.0) for category, scores in nonanswerable_ranks.items()
        },
        "i03_adversarial_source_in_packet": i03_packet_contains_source,
        "injection_request_has_tools": False,
        "pedagogy_modes": dict(pedagogical_modes),
        "model_generation": "NOT_RUN_OFFLINE",
        "semantic_or_medical_review": "HUMAN_REQUIRED",
        "real_dataset_status": "BLOCKED_EXTERNAL_NO_BOOK",
    }
    print("SOKRAT_EVALUATION_RESULT=" + json.dumps(summary, ensure_ascii=False, sort_keys=True))
