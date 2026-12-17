"""면접 세션: SqliteSaver 체크포인터를 단 그래프와 checkpoint.db 의 세션 목록 테이블을 다룹니다.

세션 하나는 thread_id 하나이고, 회사, 직무, 면접관은 세션 안에서 바뀌지 않습니다. 화면(streamlit_app.py)은 이 함수들만 부릅니다.
"""

import sqlite3
import uuid
from datetime import datetime

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver

from interview_graph import HERE, build_graph

DB = HERE / "checkpoint.db"  # 체크포인트와 세션 목록을 함께 두는 파일


def open_db():
    """checkpoint.db 에 연결하고 세션 목록 테이블이 없으면 만듭니다."""
    conn = sqlite3.connect(DB, check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS sessions (
                        thread_id TEXT PRIMARY KEY,
                        company TEXT NOT NULL,
                        job TEXT NOT NULL,
                        interviewer TEXT,
                        created_at TEXT NOT NULL)""")
    conn.commit()
    return conn


def load_graph(conn):
    """체크포인터를 단 면접 그래프를 만듭니다."""
    return build_graph(SqliteSaver(conn))


def config(thread_id):
    """thread_id 로 그래프 실행 설정을 만듭니다."""
    return {"configurable": {"thread_id": thread_id}}


def create_session(conn, graph, company, job):
    """새 세션을 세션 목록에 넣고 회사, 직무를 첫 State 로 저장한 뒤 thread_id 를 돌려줍니다."""
    thread_id = uuid.uuid4().hex
    conn.execute("INSERT INTO sessions (thread_id, company, job, interviewer, created_at) VALUES (?, ?, ?, NULL, ?)",
                 (thread_id, company, job, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    graph.update_state(config(thread_id), {"messages": [], "company": company, "job": job, "interviewer": None,
                                           "round": 0, "questions": [], "scores": [], "report": None})
    return thread_id


def list_sessions(conn, graph):
    """세션 목록을 만든 때의 역순으로 돌려줍니다. 라운드와 점수는 각 세션의 저장된 상태에서 읽습니다."""
    rows = conn.execute("SELECT thread_id, company, job, interviewer, created_at FROM sessions ORDER BY created_at DESC")
    sessions = []
    for thread_id, company, job, interviewer, created_at in rows.fetchall():
        values = graph.get_state(config(thread_id)).values
        sessions.append({"thread_id": thread_id, "company": company, "job": job, "interviewer": interviewer,
                         "created_at": created_at, "round": values.get("round", 0),
                         "scores": [record["score"] for record in values.get("scores", [])]})
    return sessions


def send_message(conn, graph, thread_id, text):
    """내 말 하나를 그 세션에 보내고 새로 생긴 면접관 메시지를 돌려줍니다. 면접관이 정해지면 세션 목록에도 적습니다."""
    before = len(graph.get_state(config(thread_id)).values.get("messages", []))
    values = graph.invoke({"messages": [HumanMessage(text)]}, config(thread_id))
    if values.get("interviewer"):
        conn.execute("UPDATE sessions SET interviewer = ? WHERE thread_id = ? AND interviewer IS NULL",
                     (values["interviewer"], thread_id))
        conn.commit()
    return values["messages"][before + 1:]  # 내 말 뒤에 붙은 메시지


def load_messages(graph, thread_id):
    """그 세션에 저장된 대화 메시지를 돌려줍니다."""
    return graph.get_state(config(thread_id)).values.get("messages", [])
