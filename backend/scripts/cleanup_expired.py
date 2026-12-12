from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.modules.privacy.retention import purge_expired_guest_data


def main() -> None:
    settings = get_settings()
    with SessionLocal() as db:
        res = purge_expired_guest_data(db, settings)
        print(
            f"Cleanup finished: reports={res.deleted_reports}, "
            f"analyses={res.deleted_analyses}, "
            f"guest_sessions={res.deleted_guest_sessions}, "
            f"files={res.deleted_files}"
        )


if __name__ == "__main__":
    main()
