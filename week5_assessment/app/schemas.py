from pydantic import BaseModel, Field

class SessionCreate(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=120)

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)

class ChatResponse(BaseModel):
    session_id: str
    answer: str
    model: str
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float

class ErrorResponse(BaseModel):
    error: str
    detail: str
    request_id: str
