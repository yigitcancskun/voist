from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class SystemSettings(Base):
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    stt_confidence_weight: Mapped[float] = mapped_column(Float, default=0.3)
    emotion_delta_threshold: Mapped[int] = mapped_column(Integer, default=15)
    max_sequential_errors: Mapped[int] = mapped_column(Integer, default=2)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
