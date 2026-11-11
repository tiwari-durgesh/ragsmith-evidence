"""Fixed question-only JSON schema for the prospectively corrected decoder."""


def completion_schema(request, evidence):
    ids = sorted({item.evidence_id for item in evidence})
    citations = {"type": "array", "items": {"type": "string"}}
    if ids:
        citations["items"]["enum"] = ids
    else:
        citations["maxItems"] = 0
    answer = {
        "type": "object",
        "properties": {
            "requirement_id": {"type": "string", "enum": [r.requirement_id for r in request.requirements]},
            "value": {"type": "string"},
            "citations": citations,
        },
        "required": ["requirement_id", "value", "citations"],
        "additionalProperties": False,
    }
    count = len(request.requirements)
    return {
        "type": "object",
        "properties": {"answers": {"type": "array", "items": answer, "minItems": count, "maxItems": count}},
        "required": ["answers"],
        "additionalProperties": False,
    }
