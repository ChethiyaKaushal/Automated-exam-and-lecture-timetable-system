"""Gemini writes the explanation the admin reads (ATG-104).

Gemini only explains. The timetable comes from the solver and the safety check; Gemini never sees student
identities and never changes times or venues. It receives the facts the workflow tools produced (status,
counts, the solver's problems with advice, safety-check issues) and turns them into plain language.
Without GEMINI_API_KEY, or when Gemini fails, the workflow keeps its fixed text.
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from langchain_core.messages import HumanMessage, SystemMessage

from app.config import Settings

SYSTEM_PROMPT = """You explain exam timetable results to a university timetabling admin.
Rules:
- Use only the facts given. Never invent exams, dates, venues or numbers.
- Never propose times or venues for individual exams; the solver decides those.
- If a timetable was found, say so in one or two sentences and mention anything the admin should check.
- If exams are missing or there is no timetable, explain the most likely causes from the listed problems,
  then list the concrete changes the admin can make (for example add exam days, add venues, change a venue
  type, use a longer time limit).
- Plain English, at most 6 short sentences, no headings, no markdown tables."""


@dataclass(frozen=True)
class ExplainFacts:
    status: str
    total_exams: int
    placed_exams: int
    days_used: int
    venues: int
    exam_days: int
    clashing_pairs: int
    problems: list[str]  # solver diagnostics with advice and unscheduled exams (explain_solver_problems tool)
    issues: list[str]  # safety-check problems (check_latest_timetable tool)
    fallback: str  # the fixed text, also used when Gemini is not available

    def to_prompt(self) -> str:
        lines = [
            f"Solver status: {self.status}",
            f"Exams scheduled: {self.placed_exams} of {self.total_exams}",
            f"Exam days in the period: {self.exam_days}; days used: {self.days_used}",
            f"Venues: {self.venues}; pairs of exams that share students: {self.clashing_pairs}",
            "Problems reported by the solver:",
            *([f"- {problem}" for problem in self.problems] or ["- none"]),
            "Problems found by the safety check:",
            *([f"- {issue}" for issue in self.issues] or ["- none"]),
            f"Short summary: {self.fallback}",
            "Write the explanation for the admin.",
        ]
        return "\n".join(lines)


Explainer = Callable[[ExplainFacts], str]


class IncompleteReplyError(Exception):
    """Gemini stopped before finishing (for example the output limit was reached); never show half a sentence."""


def gemini_explainer(settings: Settings) -> Explainer | None:
    """The Gemini explainer, or None when GEMINI_API_KEY is not set."""
    if not settings.gemini_configured:
        return None
    return _cached_explainer(settings.gemini_api_key, settings.gemini_model)


@lru_cache(maxsize=4)
def _cached_explainer(api_key: str, model: str) -> Explainer:
    # Imported here so the service and its tests start without contacting Google.
    from langchain_google_genai import ChatGoogleGenerativeAI

    llm = ChatGoogleGenerativeAI(
        # Thinking models count their thinking against this limit, so it is well above the reply length.
        model=model, google_api_key=api_key, temperature=0.2, timeout=30, max_retries=1, max_output_tokens=2048,
    )

    def explain(facts: ExplainFacts) -> str:
        reply = llm.invoke([SystemMessage(SYSTEM_PROMPT), HumanMessage(facts.to_prompt())])
        finish = str(reply.response_metadata.get("finish_reason", "STOP")).upper()
        if not finish.endswith("STOP"):
            raise IncompleteReplyError(finish)
        return reply.text.strip()

    return explain