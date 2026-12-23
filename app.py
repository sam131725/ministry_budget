"""Web UI: streamlit run app.py"""
import hmac
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

from ministry_budget import views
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


def run_with_progress(question, history):
    """Run the agents in a worker thread and show each step as it starts."""
    trace, shown = [], 0
    with ThreadPoolExecutor(max_workers=1) as pool, st.status("Thinking...") as status:
        job = pool.submit(answer, question, history, None, trace)
        while not job.done() or shown < len(trace):
            for step in trace[shown:]:
                if step["step"] != "sql" or SHOW_SQL:
                    status.update(label=LABELS[step["step"]] + "...")
                    st.write(LABELS[step["step"]])
                shown += 1
            time.sleep(0.2)
        status.update(label="Done", state="complete")
        return job.result()


def typed(text):
    """Typing effect. The text has already passed the output checks."""
    for word in text.replace("$", "\\$").split(" "):
        yield word + " "
        time.sleep(0.01)


def chat_page():
    messages = st.session_state.setdefault("messages", [])
    for message in messages:
        show(message)

    suggestion = None
    if messages:
        last_question = messages[-2]["content"]
        for i, option in enumerate(views.follow_ups(last_question, messages[-1]["content"])):
            if st.button(option, key=f"next-{len(messages)}-{i}"):
                suggestion = option

    question = st.chat_input("e.g. Top 5 ministries by allocation this year") or suggestion
    if not question:
        return
    history = [{"role": m["role"], "content": m["content"]} for m in messages]
    show({"role": "user", "content": question})
    try:
        with st.chat_message("assistant"):
            reply, trace = run_with_progress(question, history)
            st.write_stream(typed(reply))
    except Exception:
        logging.exception("request failed")
        st.error("The model service failed or is busy. Please try again.")
        return
    messages += [{"role": "user", "content": question},
                 {"role": "assistant", "content": reply, "trace": trace}]
    st.rerun()


def charts_page():
    rows = views.ministries()
    count = st.slider("Number of ministries", 5, 25, 10)
    st.subheader(f"Top {count} ministries by allocation")
    st.plotly_chart(views.allocation_chart(rows[:count]))
    name = st.selectbox("Ministry", [r[0] for r in rows], index=1)
    st.subheader(f"{name}: spending over time")
    st.plotly_chart(views.trend_chart(name))
    st.caption("Actuals, budget estimates and revised estimates are different kinds of figure.")
    with st.expander("Table view"):
        st.dataframe({"Ministry": [r[0] for r in rows], "2026-27 (Rs crore)": [r[1] for r in rows]})


def graph_page():
    names = [r[0] for r in views.ministries()]
    name = st.selectbox("Ministry", names, index=names.index("Ministry of Agriculture and Farmers Welfare")
                        if "Ministry of Agriculture and Farmers Welfare" in names else 0)
    heads = st.slider("Account heads shown per department", 1, 10, 5)
    st.plotly_chart(views.ministry_graph(name, heads), config={"scrollZoom": True})
    st.caption("Hover for amounts, drag to move, scroll to zoom. A head linked to two departments is shared.")


require_login()
PAGES = {"Chat": chat_page, "Charts": charts_page, "Knowledge graph": graph_page}
PAGES[st.sidebar.radio("View", list(PAGES))]()
