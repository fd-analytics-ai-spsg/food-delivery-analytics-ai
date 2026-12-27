
import os
import json
from dotenv import load_dotenv
from google import genai
from google.genai import types

from ai.rag import answer_review_question, ask_reviews
from ai.text_to_sql import answer_data_question, answer_numbers

load_dotenv()

PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT")
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "asia-south1")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

if not PROJECT_ID:
    raise ValueError("GOOGLE_CLOUD_PROJECT is missing from .env")

gemini_client = genai.Client(
    vertexai=True,
    project=PROJECT_ID,
    location=LOCATION
)


def classify_question(question):
    """Determine which AI component should handle the question."""

    prompt = f"""
You are an intelligent query router for a food delivery
analytics platform.

Classify the user's question into exactly one category:

RAG:
Questions about customer reviews, opinions, complaints,
feedback, satisfaction, or customer experiences.

TEXT_TO_SQL:
Questions involving numerical analysis, revenue, orders,
sales, restaurants, quantities, ratings, trends, or
aggregations in the BigQuery warehouse.

HYBRID:
Questions that require BOTH customer review information
and numerical business analytics.

Return a JSON object in this exact format:

{{
    "route": "RAG",
    "reason": "Short explanation"
}}

Allowed route values:
RAG, TEXT_TO_SQL, HYBRID

USER QUESTION:
{question}
"""

    response = gemini_client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0
        )
    )

    if not response.text:
        raise ValueError("Question classification returned no result.")

    classification = json.loads(response.text)

    route = classification.get("route", "").upper()

    if route not in {"RAG", "TEXT_TO_SQL", "HYBRID"}:
        raise ValueError(
            f"Invalid routing category: {route}"
        )

    return {
        "route": route,
        "reason": classification.get("reason", "")
    }


def synthesize_hybrid_answer(question, rag_result, sql_result):
    """Combine review insights and numerical query results."""

    prompt = f"""
You are an AI business analyst for a food delivery platform.

Answer the user's question using BOTH sources below.

CUSTOMER REVIEW FINDINGS:
{rag_result["answer"]}

BIGQUERY SQL RESULTS:
{json.dumps(sql_result["results"], default=str)}

Instructions:
- Combine qualitative and quantitative findings.
- Do not invent statistics or conclusions.
- Clearly distinguish review-based observations from
  numerical business results.
- Mention when the available information is insufficient.

USER QUESTION:
{question}

FINAL ANSWER:
"""

    response = gemini_client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.2
        )
    )

    return response.text or "Unable to generate a combined answer."


def route(question):
    """Classify and route a question to the appropriate AI component."""

    classification = classify_question(question)

    selected_route = classification["route"]
    reason = classification["reason"]

    if selected_route == "RAG":

        result = ask_reviews(question)

        return {
            "route": selected_route,
            "reason": reason,
            "answer": result["answer"],
            "sources": result["sources"]
        }

    elif selected_route == "TEXT_TO_SQL":

        result = answer_numbers(question)

        return {
            "route": selected_route,
            "reason": reason,
            "answer": "SQL query executed successfully.",
            "sql": result["sql"],
            "results": result["results"]
        }

    elif selected_route == "HYBRID":

        rag_result = ask_reviews(question)

        sql_result = answer_numbers(question)

        answer = synthesize_hybrid_answer(
            question,
            rag_result,
            sql_result
        )

        return {
            "route": selected_route,
            "reason": reason,
            "answer": answer,
            "sql": sql_result["sql"],
            "results": sql_result["results"],
            "sources": rag_result["sources"]
        }

    raise ValueError(f"Unsupported route: {selected_route}")


def process_question(question):
    """Backward-compatible alias for the main routing function."""
    return route(question)

if __name__ == "__main__":

    print("=" * 55)
    print("FOOD DELIVERY AI ANALYTICS ASSISTANT")
    print("=" * 55)

    while True:

        question = input("\nAsk a question (or type 'exit'): ")

        if question.lower().strip() in {"exit", "quit"}:
            print("Goodbye!")
            break

        if not question.strip():
            continue

        try:

            result = process_question(question)

            print("\nROUTE:", result["route"])
            print("REASON:", result["reason"])

            print("\nANSWER:")
            print(result["answer"])

            if "sql" in result:
                print("\nGENERATED SQL:")
                print(result["sql"])

                print("\nDATA RESULTS:")
                for row in result["results"]:
                    print(row)

            if "sources" in result:
                print("\nSOURCE REVIEWS:")
                for source in result["sources"]:
                    print(
                        f"\nReview {source['review_id']}: "
                        f"{source['review']}"
                    )

        except Exception as error:
            print(f"\nError: {error}")
