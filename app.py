"""The web app. Start it with:  .venv\\Scripts\\python.exe -m streamlit run app.py --server.address localhost"""
import pandas as pd
import streamlit as st

from src.ask import ask
from src.audit import RULES
from src.audit_note import RULE_TEXT, write_note
from src.config import connect
from src.llm import LLMError

st.set_page_config(page_title="Procurement Audit Analytics", layout="wide")
st.title("Procurement Audit Analytics")
st.caption("BPI Challenge 2019 data. Money values are anonymised, so they are not real euros. "
           "Questions are sent to Google Gemini, so do not type anything private.")

question_tab, first_tab, note_tab = st.tabs(["Ask a question", "Check first", "Audit note"])

with question_tab:
    with st.form("ask"):
        question = st.text_input("Your question in English",
                                 placeholder="How many simple orders were paid before the goods arrived?")
        asked = st.form_submit_button("Ask", type="primary")
    if asked and question.strip():
        try:
            with st.spinner("Writing and running the SQL..."):
                result = ask(question)
        except LLMError as error:
            st.error(str(error))
        else:
            if result.answered:
                st.write(result.message)
                st.dataframe(pd.DataFrame(result.rows, columns=result.columns), hide_index=True)
                if result.cut_off:
                    st.warning("Only the first 200 rows are shown.")
            else:
                st.warning(result.message)
            if result.sql:
                st.subheader("SQL used")
                st.code(result.sql, language="sql")

with first_tab:
    st.write("Flagged order items, ranked by simple points for each broken rule. "
             "The score says what to check first. It does not prove that something is wrong.")
    with connect(reader=True) as conn:
        counts = dict(conn.execute("SELECT priority, count(*) FROM audit_priority GROUP BY 1").fetchall())
        top = conn.execute("""
            SELECT check_rank, po_item_id, risk_score, reasons, days_paid_before_goods,
                   days_ordered_after_invoice, vendor_id, created_by
            FROM audit_priority JOIN fact_po_item USING (po_item_id)
            ORDER BY check_rank, po_item_id LIMIT 100""").fetchall()
    for box, level in zip(st.columns(3), ("high", "medium", "low")):
        box.metric(f"{level.capitalize()} priority", f"{counts.get(level, 0):,}")
    st.dataframe(pd.DataFrame(top, columns=[
        "Rank", "Order item", "Score", "Reasons", "Days paid before goods",
        "Days ordered after invoice", "Vendor", "Ordered by"], dtype=object), hide_index=True)
    st.caption("The first 100 items.")

with note_tab:
    st.write("SQL has already flagged these order items. The LLM only explains the facts, "
             "and every date and number is checked against the database.")
    rule = st.selectbox("Rule", RULES, format_func=lambda r: RULE_TEXT[r])
    with connect(reader=True) as conn:
        flagged = [r[0] for r in conn.execute(
            "SELECT po_item_id FROM audit_findings WHERE rule_name = %s ORDER BY 1 LIMIT 100",
            (rule,)).fetchall()]
    item = st.selectbox("Order item (first 100)", flagged)
    if st.button("Write audit note", type="primary", disabled=item is None):
        try:
            with st.spinner("Writing and checking the note..."):
                facts, note, problems = write_note(item)
        except LLMError as error:
            st.error(str(error))
        else:
            if note:
                st.success("Every date, number and id in this note matches the database.")
                st.write(note.what_happened)
                st.write(f"**What to check:** {note.what_to_check}")
            else:
                st.error("The note failed the check, so it is not shown: " + "; ".join(problems))
            st.subheader("Facts from the database")
            st.table(pd.DataFrame(
                [(k, "; ".join(v) if isinstance(v, list) else str(v)) for k, v in facts.items()],
                columns=["fact", "value"]))
