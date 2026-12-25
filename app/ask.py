import streamlit as st


from ai.rag import ask_reviews
from ai.router import route
from ai.text_to_sql import answer_numbers


def render(bq, ai):
    with st.expander("Advanced: choose the answer source"):   # closed; Auto by default
        mode = st.radio("Answer from", ["Auto", "Numbers", "Reviews"],
                        horizontal=True)
    st.session_state.setdefault("chat", [])
    for message in st.session_state.chat:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])


    question = st.chat_input("Ask about sales, deliveries or reviews")
    if not question:
        return
    st.session_state.chat.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)


    path = route(question, ai) if mode == "Auto" else mode.lower()
    parts = []
    with st.chat_message("assistant"):
        if path in ("numbers", "both"):
            try:
                summary, explanation, sql, df = answer_numbers(question, bq, ai)
                st.markdown(summary)
                with st.expander("How this was calculated"):   # closed until clicked
                    st.markdown(explanation)
                    st.code(sql, language="sql")
                st.dataframe(df, hide_index=True)
                parts.append(summary)
            except ValueError as err:          # blocked by the safety checks
                st.warning(f"I can't run that: {err}")
                parts.append(f"Blocked: {err}")
        if path in ("reviews", "both"):
            answer, reviews = ask_reviews(question, bq, ai)
            st.markdown(answer)
            with st.expander("Reviews used"):
                st.dataframe([dict(r.items()) for r in reviews], hide_index=True)
            parts.append(answer)
        st.caption(f"Answered from: {path}")
    st.session_state.chat.append({"role": "assistant",
                                  "content": "\n\n".join(parts)})