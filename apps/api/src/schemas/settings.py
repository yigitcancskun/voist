from pydantic import BaseModel, Field


class HandoffSettingsRead(BaseModel):
    stt_confidence_weight: float
    emotion_delta_threshold: int
    max_sequential_errors: int


class HandoffSettingsPatch(BaseModel):
    stt_confidence_weight: float | None = Field(default=None, ge=0)
    emotion_delta_threshold: int | None = Field(default=None, ge=0)
    max_sequential_errors: int | None = Field(default=None, ge=0)

