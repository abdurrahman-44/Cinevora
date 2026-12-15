"""Run an isolated, disposable API for browser integration tests."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    with TemporaryDirectory(prefix="cinevora-browser-") as temporary:
        database = (Path(temporary) / "test.db").as_posix()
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
