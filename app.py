"""Web UI: streamlit run app.py"""
import hmac
import logging
import os
import time

import streamlit as st

from ministry_budget.agents import answer

st.set_page_config(page_title="Ministry Budget", layout="centered")
st.title("Ministry Budget")
st.caption("India's Union Budget 2026-27 and World Bank data. Check important figures against the source.")


SHOW_SQL = os.getenv("SHOW_SQL") == "1"      # for demos; off for ordinary users
LABELS = {"sql_agent": "Looked up the budget database", "sql": "SQL query",
          "documents": "Searched the budget documents", "graph": "Explored the knowledge graph",
          "web_search": "Searched the web"}


def show(message):
    with st.chat_message(message["role"]):
        st.markdown(message["content"].replace("$", "\\$"))
        if message.get("trace"):
            with st.expander("How this was answered"):
                for step in message["trace"]:
                    if step["step"] == "sql" and not SHOW_SQL:
                        continue
                    st.caption(LABELS[step["step"]])
                    st.code(step["detail"], language="sql" if step["step"] == "sql" else None)


def require_login():
    """A shared password. Deployments set REQUIRE_PASSWORD so they can't start open by mistake."""
    password = os.getenv("APP_PASSWORD")
    if not password:
        if os.getenv("REQUIRE_PASSWORD"):
            st.error("APP_PASSWORD is not set, so the app is locked.")
            st.stop()
        return
    if st.session_state.get("signed_in"):
        return
    entered = st.text_input("Password", type="password")
    if entered and hmac.compare_digest(entered.encode(), password.encode()):
        st.session_state.signed_in = True
        st.rerun()
    if entered:
        time.sleep(2)          # slows down guessing
        st.error("Wrong password.")
    st.stop()


require_login()
messages = st.session_state.setdefault("messages", [])
for message in messages:
    show(message)

if question := st.chat_input("e.g. Top 5 ministries by allocation this year"):
    history = [{"role": m["role"], "content": m["content"]} for m in messages]
    show({"role": "user", "content": question})
    try:
        with st.spinner("Working..."):
            reply, trace = answer(question, history)
    except Exception:
        logging.exception("request failed")
        st.error("The model service failed or is busy. Please try again.")
        st.stop()
    messages += [{"role": "user", "content": question},
                 {"role": "assistant", "content": reply, "trace": trace}]
    show(messages[-1])
