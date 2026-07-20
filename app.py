"""Streamlit user interface for the GenAI Document Assistant."""

from __future__ import annotations

import streamlit as st

from document_assistant import (
    answer_question,
    create_challenges,
    load_document,
    summarise,
)

st.set_page_config(page_title="GenAI Document Assistant", page_icon="📄", layout="wide")
st.title("📄 GenAI Document Assistant")
st.caption("Summarise, question and study an uploaded PDF or TXT document using local Ollama inference.")

uploaded_file = st.file_uploader(
    "Upload a document",
    type=["pdf", "txt"],
    help="Maximum upload size is configured as 25 MB.",
)

if uploaded_file is None:
    st.info("Upload a PDF or UTF-8 TXT file to begin.")
    st.stop()

try:
    document = load_document(uploaded_file, uploaded_file.name)
except ValueError as exc:
    st.error(str(exc))
    st.stop()

st.success("Document processed successfully.")
with st.expander("Document metadata", expanded=False):
    st.json(document.metadata)

summary_tab, question_tab, challenge_tab = st.tabs(
    ["Summary", "Ask a question", "Challenge me"]
)

with summary_tab:
    if st.button("Generate summary", type="primary"):
        with st.spinner("Generating summary..."):
            try:
                st.write(summarise(document.text))
            except RuntimeError as exc:
                st.error(str(exc))

with question_tab:
    question = st.text_input("Question", placeholder="What is the document's main conclusion?")
    if st.button("Answer question"):
        with st.spinner("Finding relevant passages and answering..."):
            try:
                answer, context = answer_question(document.text, question)
            except (ValueError, RuntimeError) as exc:
                st.error(str(exc))
            else:
                st.markdown("### Answer")
                st.write(answer)
                with st.expander("Retrieved context"):
                    st.text(context)

with challenge_tab:
    challenge_count = st.slider("Number of questions", 1, 5, 3)
    if st.button("Generate challenges"):
        with st.spinner("Generating questions..."):
            try:
                st.session_state["challenges"] = create_challenges(
                    document.text, challenge_count
                )
            except (ValueError, RuntimeError) as exc:
                st.error(str(exc))

    for index, challenge in enumerate(st.session_state.get("challenges", []), start=1):
        st.markdown(f"### {index}. {challenge.question}")
        st.text_area("Your answer", key=f"answer_{index}")
        with st.expander("Show answer and evidence"):
            st.write(f"**Answer:** {challenge.answer}")
            st.write(f"**Evidence:** {challenge.evidence}")
