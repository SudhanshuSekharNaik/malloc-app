"""Job titles the user could also search for, each backed by words from the resume."""
from typing import Literal

from pydantic import BaseModel, ValidationError

from app.llm import call_llm
from app.services.evidence import parse_json_object, quote_in

SYSTEM_PROMPT = """You suggest job titles a candidate could also search for, using only their resume.
Return ONLY a JSON object:
{"titles": [{"title": "a title companies really post", "kind": "same work" | "step up" | "change of direction",
             "resume_quote": "exact words from the resume that support it", "why": "one short sentence"}]}
Give 5 to 8. Mostly "same work". Match the candidate's real level: no senior titles for a fresher."""


class TitleIdea(BaseModel):
    title: str
    kind: Literal["same work", "step up", "change of direction"]
    resume_quote: str
    why: str = ""


def suggest_titles(resume_text: str, known_facts: str) -> list[dict]:
    prompt = f"<known_facts>\n{known_facts or 'none'}\n</known_facts>\n\n<resume>\n{resume_text[:8000]}\n</resume>"
    data = parse_json_object(call_llm([{"role": "user", "content": prompt}], system=SYSTEM_PROMPT, max_tokens=2000))
    ideas = []
    for item in data.get("titles") if isinstance(data.get("titles"), list) else []:
        try:
            idea = TitleIdea.model_validate(item)
        except ValidationError:
            continue
        if quote_in(idea.resume_quote, resume_text):
            ideas.append(idea.model_dump())
    return ideas
