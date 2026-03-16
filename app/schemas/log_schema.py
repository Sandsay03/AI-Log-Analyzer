from pydantic import BaseModel
from typing import List

# Pydantic model for log input
class LogInput(BaseModel):

    service: str
    logs: List[str]