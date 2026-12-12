from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.db.seed import seed_cv_templates, seed_skills
from app.db.session import SessionLocal


def main() -> None:
    settings = get_settings()
    with SessionLocal() as db:
        inserted_skills = seed_skills(db, taxonomy_version=settings.taxonomy_version)
        inserted_templates = seed_cv_templates(db)
        print(
            f"Seeded {inserted_skills} skills (taxonomy {settings.taxonomy_version}) "
            f"and {inserted_templates} CV templates."
        )


if __name__ == "__main__":
    main()
