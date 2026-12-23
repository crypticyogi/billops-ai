"""Set up policy search: download the search model once, then load all policies.

    uv run python -m app.ingest

Run it again after changing a file in the policies folder.
"""

from sqlalchemy.orm import Session

from app.config import Settings
from app.db import build_engine
from app.embeddings import LocalEmbedder, download_model
from app.services.policies import load_policies


def main() -> None:
    download_model()
    engine = build_engine(Settings())
    with Session(engine) as session, session.begin():
        count = load_policies(session, LocalEmbedder())
    engine.dispose()
    print(f"Loaded {count} policy sections")


if __name__ == "__main__":
    main()
