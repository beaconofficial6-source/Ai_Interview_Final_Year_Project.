from typing import List, Optional
from pydantic import BaseModel, Field


class QuestionItem(BaseModel):
    questionNumber: int = Field(..., ge=1, description="1-based index of the question")
    questionText: str = Field(..., min_length=1, description="The generated question text")
    questionType: str = Field(
        default="MCQ",
        description="Question format: MCQ, SHORT_ANSWER, or TRUE_FALSE",
    )
    options: List[str] = Field(
        default_factory=list,
        description="Answer options for MCQ or TRUE_FALSE; empty list for SHORT_ANSWER",
    )
    correctAnswer: str = Field(..., min_length=1, description="The correct answer")
    explanation: str = Field(
        default="",
        description="Concise explanation of why the answer is correct",
    )


class AiGenerateResponse(BaseModel):
    detectedTopic: str = Field(..., description="Resolved or inferred topic title")
    summary: str = Field(
        default="",
        description="Brief 1-2 sentence summary of the source material or topic covered",
    )
    questions: List[QuestionItem] = Field(..., min_length=1)


class HealthResponse(BaseModel):
    status: str
    service: str
    model: str
    apiKeyConfigured: bool
    maxFileSizeMb: int
