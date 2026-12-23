"""Measure policy search on its own, without a language model.

Compares the search by meaning, which the application uses, with keyword search and with
a combination of both (reciprocal rank fusion).

    uv run python -m evals.retrieval

first    the right section is the first result
top 3    the right section is among the three results the assistant sees
"""

import json
import time
from pathlib import Path
from typing import Any

from sqlalchemy import Text, cast, func, literal_column, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import build_engine
from app.embeddings import LocalEmbedder
from app.models import PolicySection
from app.services.policies import rank_by_meaning, search_policies

QUESTIONS = Path(__file__).parent / "policy_questions.json"


def rank_by_words(session: Session, query: str) -> list[int]:
    """Section IDs that share words with the question, best first."""
    english: Any = literal_column("'english'::regconfig")
    # plainto_tsquery safely parses any text but requires all words. Any word is enough here.
    words = func.replace(cast(func.plainto_tsquery(english, query), Text), "&", "|")
    wanted = cast(words, TSQUERY)
    document = func.to_tsvector(english, PolicySection.heading + " " + PolicySection.content)
    rank = func.ts_rank(document, wanted)
    return list(
        session.scalars(
            select(PolicySection.id)
            .where(document.op("@@")(wanted))
            .order_by(rank.desc(), PolicySection.id)
            .limit(10)
        )
    )


def combine(*rankings: list[int]) -> list[int]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for position, section_id in enumerate(ranking, start=1):
            scores[section_id] = scores.get(section_id, 0) + 1 / (60 + position)
    return sorted(scores, key=lambda i: scores[i], reverse=True)


def main() -> None:
    cases = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    covered = [case for case in cases if case["source"]]
    embedder = LocalEmbedder()
    engine = build_engine(Settings())
    with Session(engine) as session:
        names = {s.id: s.source for s in session.scalars(select(PolicySection))}
        rankings: dict[str, list[list[str]]] = {
            "words": [],
            "combined": [],
            "meaning": [],
            "in the app": [],
        }
        similarities, seconds = [], 0.0
        for case in covered:
            question = case["question"]
            meaning = rank_by_meaning(session, embedder, question)
            similarities.append(max(meaning.values()))
            words = rank_by_words(session, question)
            both = combine(list(meaning), words)
            for method, ids in (("words", words), ("combined", both), ("meaning", list(meaning))):
                rankings[method].append([names[i] for i in ids[:3]])
            started = time.perf_counter()
            hits = search_policies(session, embedder, question).sections
            seconds += time.perf_counter() - started
            rankings["in the app"].append([hit.source for hit in hits])

        for method, results in rankings.items():
            pairs = list(zip(covered, results, strict=True))
            first = sum(found[:1] == [case["source"]] for case, found in pairs)
            top = sum(case["source"] in found for case, found in pairs)
            print(f"{method:10} first {first}/{len(covered)}  top 3 {top}/{len(covered)}")
        for case, found in zip(covered, rankings["in the app"], strict=True):
            if case["source"] not in found:
                print(f"  missed: {case['question']} expected {case['source']}, got {found}")

        print(f"lowest similarity of a covered question: {min(similarities):.3f}")
        for case in cases:
            if case["source"] is None:
                best = max(rank_by_meaning(session, embedder, case["question"]).values())
                count = len(search_policies(session, embedder, case["question"]).sections)
                print(f"  off-topic: best {best:.3f}, {count} results  {case['question']}")
        print(f"average time per search: {seconds / len(covered) * 1000:.0f} ms")
    engine.dispose()


if __name__ == "__main__":
    main()
