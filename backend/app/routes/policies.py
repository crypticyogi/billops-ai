"""Search the company policies without the assistant."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.embeddings import get_embedder
from app.routes.billing import DbSession
from app.services.policies import PolicySearchResult, search_policies

router = APIRouter(prefix="/api/policies", tags=["policies"])


@router.get("/search")
def search(
    session: DbSession, q: Annotated[str, Query(min_length=3, max_length=300)]
) -> PolicySearchResult:
    return search_policies(session, get_embedder(), q)
