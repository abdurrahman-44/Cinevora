from sqlalchemy import JSON, Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class PlatformSettings(Base):
    __tablename__ = "platform_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brand_name: Mapped[str] = mapped_column(String(60), nullable=False, default="Cinevora")
    maintenance: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    featured_movie_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
