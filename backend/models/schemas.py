"""Validated request, symptom, fuzzy, evidence, and response contracts."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, StrictFloat, StrictInt, ValidationError, model_validator


class ChatHistoryMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1000)
    product_ids: list[int] = Field(default_factory=list, max_length=6)
    is_fallback: bool = False


class SymptomSliders(BaseModel):
    model_config = ConfigDict(extra="forbid")
    jerawat: float = Field(ge=0, le=5)
    iritasi: float = Field(ge=0, le=5)
    keminyakan: float = Field(ge=0, le=5)
    kekeringan: float = Field(ge=0, le=5)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None
    history: list[ChatHistoryMessage] = Field(default_factory=list, max_length=6)
    sliders: SymptomSliders | None = None
    interactive: bool = False
    client_request_id: str | None = Field(default=None, min_length=1, max_length=120)
    action: Literal["confirm_symptoms", "correct_symptoms", "submit_severity", "reset"] | None = None
    symptom_updates: dict | None = None
    severities: dict[str, StrictFloat | StrictInt] | None = None


class SymptomScores(BaseModel):
    """Explicitly reported symptom scores; None means the user did not say."""
    model_config = ConfigDict(extra="forbid")
    keminyakan: float | None = Field(default=None, ge=0, le=10)
    jerawat: float | None = Field(default=None, ge=0, le=10)
    iritasi: float | None = Field(default=None, ge=0, le=10)
    kekeringan: float | None = Field(default=None, ge=0, le=10)

class FuzzyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keminyakan: float = Field(ge=0, le=10)
    jerawat: float = Field(ge=0, le=10)
    iritasi: float = Field(ge=0, le=10)
    kekeringan: float = Field(ge=0, le=10)


class KnowledgeDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)
    source: str = Field(min_length=1)
    source_url: AnyHttpUrl
    category: str = Field(min_length=1)
    publication_date: date | None = None
    last_reviewed_date: date
    verification_status: Literal["verified", "needs_review"]


class StoreProduct(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int
    name: str = Field(min_length=1)
    category: Literal["Cleanser", "Moisturizer", "Serum", "Sunscreen"]
    price: int = Field(ge=0)
    rating: float = Field(ge=0, le=5)
    # Storefront assets may be served from the app's public directory.
    image: str = Field(min_length=1)
    description: str = Field(min_length=1)
    ingredients: list[str]
    skin: str = Field(min_length=1)


class ChatResponse(BaseModel):
    ok: bool
    reply: str
    products: list[StoreProduct] | None = None
    prompt_sliders: dict[str, int] | None = None
    fuzzy_detail: dict | None = None
    quick_replies: list[str | dict] | None = None
    is_fallback: bool = False
    fallback_reason: str | None = None
    trace_id: str | None = None
    conversation: dict | None = None
    message: dict | None = None
    assessment: dict | None = None


class ProductChatResult(BaseModel):
    reply: str
    products: list[StoreProduct] = Field(default_factory=list)
    prompt_sliders: dict[str, int] | None = None
    fuzzy_detail: dict | None = None
    quick_replies: list[str | dict] | None = None
    is_fallback: bool = False
    fallback_reason: str | None = None

    @model_validator(mode="after")
    def validate_fallback_metadata(self):
        if self.fallback_reason is not None and not self.fallback_reason.strip():
            raise ValueError("fallback_reason must not be empty")
        if self.fallback_reason and not self.is_fallback:
            self.is_fallback = True
        elif self.is_fallback and not self.fallback_reason:
            raise ValueError("fallback_reason is required when is_fallback is true")
        return self


class GeneratedAnswer(BaseModel):
    model_config = ConfigDict(extra="ignore")
    answer: str = Field(min_length=1, max_length=3000)
    source_ids: list[str] = Field(default_factory=list)


def validate_chat_request(data):
    try:
        request = ChatRequest.model_validate(data)
        result = {"message": request.message}
        if request.conversation_id:
            result["conversation_id"] = str(request.conversation_id)
        if request.history:
            result["history"] = [item.model_dump(mode="json") for item in request.history]
        if request.sliders is not None:
            result["sliders"] = request.sliders.model_dump()
        if request.interactive:
            result["interactive"] = True
        if request.client_request_id:
            result["client_request_id"] = request.client_request_id
        if request.action:
            result["action"] = request.action
        if request.symptom_updates is not None:
            result["symptom_updates"] = request.symptom_updates
        if request.severities is not None:
            result["severities"] = request.severities
        return result, None
    except ValidationError as exc:
        if not isinstance(data, dict):
            return None, "Body request harus berupa JSON object."
        if not isinstance(data.get("message"), str) or not data.get("message", "").strip():
            return None, "Pesan tidak boleh kosong."
        if len(data.get("message", "")) > 4000:
            return None, "Pesan terlalu panjang (maksimal 4000 karakter)."
        return None, "Format request tidak valid."


def chat_response(
    ok,
    reply,
    products=None,
    is_fallback=False,
    fallback_reason=None,
    trace_id=None,
    prompt_sliders=None,
    fuzzy_detail=None,
    quick_replies=None,
    conversation=None,
    message=None,
    assessment=None,
):
    return ChatResponse(
        ok=ok,
        reply=reply,
        products=products,
        prompt_sliders=prompt_sliders,
        fuzzy_detail=fuzzy_detail,
        quick_replies=quick_replies,
        conversation=conversation,
        message=message,
        assessment=assessment,
        is_fallback=is_fallback,
        fallback_reason=fallback_reason,
        trace_id=trace_id,
    ).model_dump(mode="json", exclude_none=True)
