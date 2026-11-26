from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, FiniteFloat, StringConstraints

class SurveyStack(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    origin: Optional[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]] = None
    length: FiniteFloat
    perforation: FiniteFloat
    wet: Optional[FiniteFloat] = None
    pieces: int


class ConfirmMoisture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stack: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    wet: FiniteFloat
