"""Run an isolated, disposable API for browser integration tests."""

import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    with TemporaryDirectory(prefix="cinevora-browser-") as temporary:
        database = (Path(temporary) / "test.db").as_posix()
        catalog_db = os.environ.get("CINEVORA_TEST_CATALOG_DB")
        if catalog_db:
            # Read the verified catalog from a snapshot; all test mutations stay in the temp DB.
            source_uri = f"{Path(catalog_db).resolve().as_uri()}?mode=ro"
            with (
                closing(sqlite3.connect(source_uri, uri=True)) as source,
                closing(sqlite3.connect(database)) as destination,
            ):
                source.backup(destination)
        env = {
            **os.environ,
            "DATABASE_URL": f"sqlite:///{database}",
            "APP_ENV": "test",
            "COOKIE_SECURE": "false",
            "ALLOWED_ORIGINS": "http://127.0.0.1:3001",
            "MEDIA_REVIEW_ENABLED": "false",
            "PYTHONPATH": str(root / "backend"),
        }
        subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
            cwd=root,
            env=env,
            check=True,
        )
        studio_manifest = os.environ.get("CINEVORA_TEST_STUDIO_MANIFEST")
        if studio_manifest:
            env["MEDIA_STORAGE_DIR"] = str(Path(temporary) / "media")
            env["FFPROBE_PATH"] = os.environ.get("CINEVORA_TEST_FFPROBE", "ffprobe")
            subprocess.run([sys.executable, "-c", """
import os
from app import catalog
from app.accounts.models import User
from app.accounts.security import hash_secret
from app.db import SessionLocal
with SessionLocal() as db:
    db.add(User(email="studio-operator@example.com", role_key="administrator",
                password_hash=hash_secret(os.environ["CINEVORA_TEST_STUDIO_PASSWORD"])))
    db.commit()
"""], cwd=root, env=env, check=True)
            Path(studio_manifest).write_text(json.dumps({
                key: env[key] for key in ("DATABASE_URL", "MEDIA_STORAGE_DIR", "FFPROBE_PATH")
            }), encoding="utf-8")
        return subprocess.call(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            cwd=root,
            env=env,
        )


if __name__ == "__main__":
    raise SystemExit(main())
