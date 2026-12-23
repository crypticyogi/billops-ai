"""Load policy documents and find the sections that answer a question.

Search compares the meaning of the question with the meaning of each section, using
vectors. Adding keyword search made the results worse, see evals/README.md.
"""

import re
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.embeddings import QUERY_PREFIX, Embedder, SearchNotReadyError
from app.models import PolicySection

POLICY_FOLDER = Path(__file__).parents[2] / "policies"
# Sections below this similarity are left out. Rather too low than too high: the model
# can ignore an unsuitable section, but it cannot use one that it never sees.
MIN_SIMILARITY = 0.55


class PolicyHit(BaseModel):
    source: str  # for example "POL-02 §1"
    policy_title: str
    heading: str
    content: str
    similarity: float


class PolicySearchResult(BaseModel):
    query: str
    sections: list[PolicyHit]


def read_policy(name: str, text: str) -> list[PolicySection]:
    """Split a Markdown document into one section per "## " heading."""
    match = re.match(r"(POL-\d+)", name)
    title, *parts = re.split(r"^## ", text, flags=re.MULTILINE)
    if match is None or not title.startswith("# ") or not parts:
        raise ValueError(f"{name} must be named POL-<number>, with a title and sections")
    sections = []
    for number, part in enumerate(parts, start=1):
        heading, _, content = part.partition("\n")
        sections.append(
            PolicySection(
                policy_id=match.group(1),
                policy_title=title.removeprefix("# ").strip(),
                section_number=number,
                heading=heading.strip(),
                content=" ".join(content.split()),
            )
        )
    return sections


def load_policies(session: Session, embedder: Embedder, folder: Path = POLICY_FOLDER) -> int:
    """Replace all stored sections with the files in the folder. The caller commits."""
    sections = [
        section
        for path in sorted(folder.glob("*.md"))
        for section in read_policy(path.stem, path.read_text(encoding="utf-8"))
    ]
    vectors = embedder.embed([f"{s.policy_title}: {s.heading}. {s.content}" for s in sections])
    for section, vector in zip(sections, vectors, strict=True):
        section.embedding = vector
    session.execute(delete(PolicySection))
    session.add_all(sections)
    session.flush()
    return len(sections)


def rank_by_meaning(session: Session, embedder: Embedder, query: str) -> dict[int, float]:
    """Section IDs with their similarity to the question, best first."""
    vector = embedder.embed([QUERY_PREFIX + query])[0]
    distance = PolicySection.embedding.cosine_distance(vector)
    rows = session.execute(select(PolicySection.id, 1 - distance).order_by(distance).limit(10))
    return {section_id: similarity for section_id, similarity in rows}


def search_policies(
    session: Session, embedder: Embedder, query: str, *, limit: int = 3
) -> PolicySearchResult:
    if session.scalar(select(PolicySection.id).limit(1)) is None:
        raise SearchNotReadyError("No policies are loaded. Run: uv run python -m app.ingest")
    similarity = rank_by_meaning(session, embedder, query)
    best = [i for i, value in similarity.items() if value >= MIN_SIMILARITY][:limit]
    found = session.scalars(select(PolicySection).where(PolicySection.id.in_(best)))
    sections = {section.id: section for section in found}
    return PolicySearchResult(
        query=query,
        sections=[
            PolicyHit(
                source=sections[i].source,
                policy_title=sections[i].policy_title,
                heading=sections[i].heading,
                content=sections[i].content,
                similarity=round(similarity[i], 3),
            )
            for i in best
        ],
    )
