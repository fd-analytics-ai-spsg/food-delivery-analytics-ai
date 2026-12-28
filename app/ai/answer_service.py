"""Shared Ask orchestration, also used by the end-to-end evaluation runner."""
from dataclasses import dataclass, field
from .router import route
from .text_to_sql import answer_numbers
from .rag import ask_reviews

@dataclass
class Answer:
    path: str
    numbers: str = ""
    explanation: str = ""
    sql: str = ""
    dataframe: object = None
    review_answer: str = ""
    reviews: list = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def resolve_numeric_scope(frame):
    """Use a unique result city/restaurant when the question refers to 'there'."""
    if frame is None or frame.empty:
        return {}
    scope = {}
    for col, key in [("city", "city"), ("restaurant_name", "restaurant"), ("area", "area")]:
        if col in frame.columns:
            values = list(dict.fromkeys(str(x) for x in frame[col].dropna()))
            if len(values) == 1:
                scope[key] = values[0]
    return scope


def needs_numeric_scope(question):
    q = question.casefold()
    import re
    q = re.sub(r"\b(?:is|are|was|were)\s+there\b", " ", q)
    return bool(re.search(r"\b(?:there|that city|that restaurant|that outlet|those cities|those restaurants|those outlets)\b", q))


def answer_question(question, bq, ai, mode="auto"):
    # Refuse obvious requests for mutations or restricted data before calling
    # a model. Generated SQL is still independently checked by sql_safety.
    import re
    if re.search(r"\b(?:drop\s+table|delete\s+from|insert\s+into|update\s+\S+\s+set|"
                 r"truncate\s+table|alter\s+table|create\s+table|export\s+data|"
                 r"fd_raw|fd_staging|fd_ai|external_query|user_id)\b", question, re.I):
        return Answer(path="blocked", errors=["Only read-only business questions using approved marts are supported."])
    try:
        path = route(question, ai) if mode.lower() == "auto" else mode.lower()
        if path not in ("numbers", "reviews", "both"):
            raise ValueError("Invalid route.")
    except Exception:
        return Answer(path="unavailable", errors=["Could not choose an answer source. Select Numbers or Reviews manually."])
    result = Answer(path=path)
    if path in ("numbers", "both"):
        try:
            result.numbers, result.explanation, result.sql, result.dataframe = answer_numbers(question, bq, ai)
        except ValueError as exc:
            result.errors.append(f"Numbers not executed or not available: {exc}")
        except Exception as exc:
            result.errors.append(f"Numbers unavailable ({type(exc).__name__}). Check the deployed marts, model and permissions.")
    if path in ("reviews", "both"):
        resolved = None
        if path == "both" and needs_numeric_scope(question):
            resolved = resolve_numeric_scope(result.dataframe)
            if not resolved or not any(key in resolved for key in ("city", "restaurant")):
                result.errors.append("Review scope could not be resolved from the numerical answer; please identify a city or restaurant.")
                return result
        try:
            result.review_answer, result.reviews = ask_reviews(question, bq, ai, resolved=resolved)
        except Exception as exc:
            result.errors.append(f"Review answers unavailable ({type(exc).__name__}). Check the review search mart, model and permissions.")
    return result
