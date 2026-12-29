"""What the model must return, and what the API returns to the UI."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- written by the model -----------------------------------------------------


class DraftCitation(Strict):
    source_id: str
    quote: str


class Draft(Strict):
    answer: str
    status: Literal["answered", "not_found"]
    citations: list[DraftCitation]
    confidence: Literal["high", "medium", "low"]


class RouteDecision(Strict):
    category: Literal["company", "greeting", "off_topic"]
    standalone_question: str


class Claim(Strict):
    claim: str
    supported: bool
    reason: str


class Verdict(Strict):
    claims: list[Claim]


class Scores(Strict):
    scores: list[float]


# --- returned to the client ---------------------------------------------------


class Citation(BaseModel):
    number: int
    kind: Literal["document", "product", "order"]
    title: str
    quote: str
    document_id: UUID | None = None
    chunk_id: UUID | None = None


class PendingAction(BaseModel):
    id: UUID
    kind: Literal["create_ticket"] = "create_ticket"
    summary: str
    priority: Literal["low", "normal", "high"]


class AgentAnswer(BaseModel):
    """The final answer. `actions_taken` is filled in by the server from what really ran, so
    the model can't claim to have done something it didn't do."""

    request_id: UUID
    status: Literal["answered", "not_found", "unverified", "off_topic", "greeting"]
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"]
    actions_taken: list[str] = Field(default_factory=list)
    pending_action: PendingAction | None = None
    verified: bool = False
    cached: bool = False
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0
    latency_ms: int = 0


def json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """A schema both providers accept in strict mode: references inlined, titles dropped."""
    schema = model.model_json_schema()
    definitions = schema.pop("$defs", {})

    def clean(node: Any) -> Any:
        if isinstance(node, list):
            return [clean(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return clean(definitions[node["$ref"].rpartition("/")[2]])
        out: dict[str, Any] = {}
        for key, value in node.items():
            if key == "properties":
                out[key] = {name: clean(child) for name, child in value.items()}
            elif key not in ("title", "default"):
                out[key] = clean(value)
        if out.get("type") == "object":
            out["required"] = list(out.get("properties", {}))
        return out

    return clean(schema)
