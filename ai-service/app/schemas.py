from typing import List
from pydantic import BaseModel, Field


class QuestionItem(BaseModel):
    questionNumber: int = Field(..., ge=1, description="1-based index of the question")
    questionText: str = Field(..., min_length=1, description="The generated question text")
    questionType: str = Field(
        default="MCQ",
        description="Question format: MCQ, SHORT_ANSWER, or TRUE_FALSE",
    )
    options: List[str] = Field(
        ...,
        description="4 answer options for MCQ, ['True', 'False'] for TRUE_FALSE, or [] for SHORT_ANSWER",
    )
    correctAnswer: str = Field(..., min_length=1, description="The correct answer")
    explanation: str = Field(
        ...,
        min_length=1,
        description="Concise explanation of why the answer is correct",
    )


class RagSourceItem(BaseModel):
    title: str
    url: str = ""
    sourceType: str = "web"


class AiGenerateResponse(BaseModel):
    detectedTopic: str = Field(..., description="Resolved or inferred topic title")
    summary: str = Field(
        ...,
        min_length=1,
        description="Brief 1-2 sentence summary of the source material or topic covered",
    )
    questions: List[QuestionItem] = Field(..., min_length=1)
    ragUsed: bool = Field(
        default=False,
        description="Whether RAG retrieval / MCP web search grounded the generation",
    )
    sources: List[RagSourceItem] = Field(
        default_factory=list,
        description="Retrieved sources (web URLs or uploaded document)",
    )


class HealthResponse(BaseModel):
    status: str
    service: str
    provider: str
    model: str
    embedModel: str
    ollamaReachable: bool
    modelAvailable: bool
    tavilyConfigured: bool
    maxFileSizeMb: int
