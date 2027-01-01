"""
malloc() frontend: chat + job application tracker.

User -> Streamlit -> FastAPI -> LLM -> Response  (Chat tab)
User -> Streamlit -> FastAPI -> SQLite            (Job Tracker tab)

Run the FastAPI backend first (`uvicorn app.main:app --reload`), then:

    streamlit run streamlit_app.py
"""
import os
from datetime import datetime

import requests
import streamlit as st

# Priority: Streamlit secrets -> Environment variable -> Default localhost
def get_api_url() -> str:
    if "api_url" in st.session_state and st.session_state.api_url:
        return st.session_state.api_url.rstrip("/")
    try:
        if hasattr(st, "secrets") and "API_URL" in st.secrets:
            return str(st.secrets["API_URL"]).rstrip("/")
    except Exception:
        pass
    return os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")

API_URL = get_api_url()

st.set_page_config(page_title="malloc()", page_icon=":brain:", layout="wide")
st.title("malloc()")
st.caption("memory allocated for you")

if "http" not in st.session_state:
    st.session_state.http = requests.Session()  # keeps this visitor's private session cookie
if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = None
if "messages" not in st.session_state:
    st.session_state.messages = []  # [{"role": "user"|"assistant", "content": str}]

# Helper to check backend health
def check_backend_health(url: str) -> bool:
    try:
        r = requests.get(f"{url}/health", timeout=3)
        return r.status_code == 200
    except Exception:
        return False

with st.sidebar:
    st.subheader("Session")
    st.text(f"conversation: {st.session_state.conversation_id or '(new)'}")
    if st.button("New conversation"):
        st.session_state.conversation_id = None
        st.session_state.messages = []
        st.rerun()

    st.markdown("---")
    st.subheader("Backend Status")
    is_healthy = check_backend_health(API_URL)
    if is_healthy:
        st.success(f"Connected to API (`{API_URL}`)")
    else:
        st.error(f"Backend unreachable at `{API_URL}`")
        with st.expander("Configure API URL"):
            custom_url = st.text_input("Custom Backend URL", value=API_URL)
            if st.button("Apply URL"):
                st.session_state.api_url = custom_url
                st.rerun()

chat_tab, jobs_tab = st.tabs(["💬 Career agent", "📋 Job Tracker"])

# ---------------------------------------------------------------- Chat tab
with chat_tab:
    st.caption("Plain chat with memory extraction running in the background")

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    prompt = st.chat_input("Say something to malloc()")
    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            placeholder = st.empty()
            placeholder.markdown("Thinking...")
            try:
                resp = st.session_state.http.post(
                    f"{API_URL}/chat",
                    json={
                        "conversation_id": st.session_state.conversation_id,
                        "message": prompt,
                    },
                    timeout=180,
                )
                resp.raise_for_status()
                data = resp.json()
                st.session_state.conversation_id = data["conversation_id"]
                reply = data["reply"]
                for step in data["steps"]:  # the agent's reply does not repeat long results
                    if step["action"] == "draft_message" and step["ok"]:
                        reply += f"\n\n---\n\n**{step['result']['subject']}**\n\n{step['result']['text']}"
                    elif step["ok"]:
                        with st.expander(step["action"].replace("_", " ").capitalize()):
                            st.json(step["result"])
            except requests.exceptions.ConnectionError:
                reply = "Can't reach the malloc() backend. Is `uvicorn app.main:app --reload` running?"
            except requests.exceptions.HTTPError as exc:
                reply = f"Backend error: {exc.response.status_code} — {exc.response.text}"

            placeholder.markdown(reply)

        st.session_state.messages.append({"role": "assistant", "content": reply})

# ------------------------------------------------------------ Job Tracker tab
# ---------------------------------------------------------------- Job Tracker tab
with jobs_tab:

    # Reminder banner - what's overdue for follow-up
    try:
        due_resp = st.session_state.http.get(f"{API_URL}/jobs/due-followups", timeout=10)
        due_resp.raise_for_status()
        due = due_resp.json()
    except requests.exceptions.RequestException:
        due = []

    if due:
        st.warning(
            f"**{len(due)} application(s) due for follow-up:** "
            + ", ".join(f"{j['company']} ({j['role_title']})" for j in due)
        )

    st.subheader("Log a new application")
    with st.form("new_job_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        company = col1.text_input("Company")
        role_title = col2.text_input("Role")
        col3, col4 = st.columns(2)
        job_url = col3.text_input("Job posting URL (optional)")
        follow_up_days = col4.number_input("Follow up after (days)", min_value=1, max_value=90, value=7)
        notes = st.text_area("Notes (optional)")
        submitted = st.form_submit_button("Add application")

        if submitted:
            if not company or not role_title:
                st.error("Company and Role are required.")
            else:
                try:
                    resp = st.session_state.http.post(
                        f"{API_URL}/jobs",
                        json={
                            "company": company,
                            "role_title": role_title,
                            "job_url": job_url or None,
                            "notes": notes or None,
                            "follow_up_days": int(follow_up_days),
                        },
                        timeout=10,
                    )
                    resp.raise_for_status()
                    st.success(f"Added {company} — {role_title}")
                    st.rerun()
                except requests.exceptions.RequestException as exc:
                    st.error(f"Failed to add application: {exc}")

    st.subheader("Your applications")
    try:
        list_resp = st.session_state.http.get(f"{API_URL}/jobs", timeout=10)
        list_resp.raise_for_status()
        jobs = list_resp.json()
    except requests.exceptions.RequestException as exc:
        jobs = []
        st.error(f"Couldn't load applications: {exc}")

    if not jobs:
        st.caption("No applications logged yet.")

    STATUS_OPTIONS = ["contacted", "applied", "interview", "offer", "rejected", "no_response"]

    for job in jobs:
        with st.expander(f"{job['company']} — {job['role_title']}  ·  {job['status']}"):
            c1, c2, c3 = st.columns([2, 2, 1])
            new_status = c1.selectbox(
                "Status",
                STATUS_OPTIONS,
                index=STATUS_OPTIONS.index(job["status"]) if job["status"] in STATUS_OPTIONS else 0,
                key=f"status_{job['id']}",
            )
            c2.text(f"Applied: {job['applied_date'][:10]}")
            c2.text(f"Follow-up: {(job['follow_up_date'] or '')[:10]}")
            if job.get("job_url"):
                c1.markdown(f"[Job posting]({job['job_url']})")
            if job.get("notes"):
                st.caption(job["notes"])

            if c3.button("Update", key=f"update_{job['id']}"):
                try:
                    st.session_state.http.patch(
                        f"{API_URL}/jobs/{job['id']}",
                        json={"status": new_status},
                        timeout=10,
                    ).raise_for_status()
                    st.rerun()
                except requests.exceptions.RequestException as exc:
                    st.error(f"Update failed: {exc}")

            if c3.button("Delete", key=f"delete_{job['id']}"):
                try:
                    st.session_state.http.delete(f"{API_URL}/jobs/{job['id']}", timeout=10).raise_for_status()
                    st.rerun()
                except requests.exceptions.RequestException as exc:
                    st.error(f"Delete failed: {exc}")
