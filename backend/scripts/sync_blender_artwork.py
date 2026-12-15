"""Apply curated, attributed artwork to matching Blender catalog records."""

from sqlalchemy import select

from app.catalog.models import Movie
from app.catalog.providers.blender import PROJECTS
from app.db import SessionLocal


def main() -> int:
    with SessionLocal() as session:
        updated = 0
        for video_id, project in PROJECTS.items():
            movie = session.scalar(select(Movie).where(
                Movie.source_provider == "blender_open_movies",
                Movie.source_url == f"https://video.blender.org/videos/watch/{video_id}",
                Movie.license_url == project.license_url,
                Movie.rights_holder == project.rights_holder,
                Movie.attribution == project.attribution,
            ))
            if movie and project.poster_url and movie.poster_url != project.poster_url:
                movie.poster_url = project.poster_url
                updated += 1
        session.commit()
    print(f"Updated {updated} matching artwork records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
