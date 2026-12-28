import streamlit as st

from ai.answer_service import answer_question


def show_answer(answer):
    if answer.numbers:
        st.markdown(answer.numbers)
        if answer.sql:
            with st.expander("How this was calculated"):
                st.markdown(answer.explanation)
                st.code(answer.sql, language="sql")
            if answer.dataframe is not None and not answer.dataframe.empty:
                st.dataframe(answer.dataframe, hide_index=True)
    if answer.review_answer:
        st.markdown(answer.review_answer)
        if answer.reviews:
            with st.expander("Reviews used"):
                st.dataframe([dict(r.items()) for r in answer.reviews], hide_index=True)
    for error in answer.errors:
        st.warning(error)
    st.caption(f"Answered from: {answer.path}")


def render(bq, ai):
    with st.expander("Advanced: choose the answer source"):
        mode = st.radio("Answer from", ["Auto", "Numbers", "Reviews", "Both"], horizontal=True)
    # History stores the complete answer including evidence rather than losing
    # SQL and citations on rerun. Use a new state key for the revised structure.
    st.session_state.setdefault("ask_history_v2", [])
    history = st.session_state.ask_history_v2
    if st.button("Clear conversation"):
        history.clear()
        st.rerun()
    for message in history:
        with st.chat_message("user"):
            st.markdown(message["question"])
        with st.chat_message("assistant"):
            show_answer(message["answer"])
    question = st.chat_input("Ask about sales, deliveries or reviews", max_chars=2000)
    if not question or not question.strip():
        return
    question = question.strip()
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Checking the data and reviews..."):
            answer = answer_question(question, bq, ai, mode)
        show_answer(answer)
    history.append({"question": question, "answer": answer})
