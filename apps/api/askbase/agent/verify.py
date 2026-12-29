"""Checks a draft before the user sees it as an answer.

Two passes. The first is plain code: every quote has to exist in the source it names. The
second is a cheap model that reads the draft next to all the evidence and looks for claims
the evidence doesn't support.
"""

import re

from askbase.agent import prompts
from askbase.agent.schema import Citation, Draft, Verdict, json_schema
from askbase.agent.tools import Source, Toolbox
from askbase.llm.base import LlmRequest, ProviderError, UserMessage
from askbase.llm.router import LlmSession

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
DASHES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\u00a0": " "})


def normalize(text: str) -> str:
    """Case, spacing, Markdown marks and typographic quotes don't make a quote wrong."""
    text = re.sub(r"[*_`|]+", " ", text.translate(DASHES))
    return re.sub(r"\s+", " ", text).strip().lower()


def check_citations(draft: Draft, toolbox: Toolbox) -> list[str]:
    problems = []
    for citation in draft.citations:
        source = toolbox.sources.get(citation.source_id)
        if source is None:
            problems.append(f"Citation {citation.source_id} doesn't match any tool result.")
        elif not normalize(citation.quote):
            problems.append(f"The quote for {citation.source_id} is empty.")
        elif normalize(citation.quote) not in normalize(source.text):
            problems.append(
                f'"{citation.quote[:120]}" is not in {citation.source_id}. Copy it exactly.'
            )
    if draft.status == "answered" and not draft.citations and toolbox.pending_action is None:
        problems.append("The answer has no citations. Cite the sources it is based on.")
    return problems


def unseen_numbers(answer: str, evidence: str) -> list[str]:
    known = {number.replace(",", "") for number in NUMBER.findall(evidence)}
    seen = dict.fromkeys(NUMBER.findall(answer))
    return [number for number in seen if number.replace(",", "") not in known]


def evidence_text(sources: list[Source]) -> str:
    return "\n\n".join(
        f'<source id="{source.id}" title="{source.title}">\n{source.text}\n</source>'
        for source in sources
    )


async def check_claims(
    session: LlmSession, question: str, draft: Draft, toolbox: Toolbox
) -> list[str]:
    evidence = evidence_text(list(toolbox.sources.values()))
    odd = unseen_numbers(draft.answer, f"{evidence}\n{question}")
    hint = (
        f"\n\nThese numbers are in the draft but not in the evidence, so check how they were "
        f"worked out: {', '.join(odd)}."
        if odd
        else ""
    )
    call = await session.complete(
        LlmRequest(
            purpose="verify",
            system=prompts.VERIFY,
            messages=[
                UserMessage(
                    f"<evidence>\n{evidence}\n</evidence>\n\n{question}\n\n"
                    f"<draft>\n{draft.answer}\n</draft>{hint}"
                )
            ],
            schema=json_schema(Verdict),
            effort="low",
            max_tokens=8_000,
        )
    )
    try:
        verdict = Verdict.model_validate_json(call.completion.text)
    except ValueError as error:
        raise ProviderError("the verifier returned an invalid reply") from error
    return [
        f'Not supported by the evidence: "{claim.claim}". {claim.reason}'
        for claim in verdict.claims
        if not claim.supported
    ]


def resolve_citations(draft: Draft, toolbox: Toolbox) -> list[Citation]:
    seen: dict[tuple[str, str], Citation] = {}
    for item in draft.citations:
        source = toolbox.sources[item.source_id]
        key = (source.id, normalize(item.quote))
        if key not in seen:
            seen[key] = Citation(
                number=len(seen) + 1,
                kind=source.kind,
                title=source.title,
                quote=item.quote,
                document_id=source.document_id,
                chunk_id=source.chunk_id,
            )
    return list(seen.values())
