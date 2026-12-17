"""4단계 결과 확인: 회사나 직무가 다른 세션 둘을 두 라운드씩 진행한 뒤 새 연결로 목록과 상태를 보이고, 한 세션만 한 라운드 더 진행합니다.

이 폴더에서 실행합니다: uv run python step4_check_sessions.py
확인을 깨끗이 하려고 시작할 때 checkpoint.db(-wal, -shm 포함)를 지웁니다.
"""

from interview_graph import llm
from interview_sessions import DB, config, create_session, list_sessions, load_graph, open_db, send_message
from step2_check_solar import ANSWER_PROMPT

SESSIONS = [("업스테이지", "데이터 엔지니어", "압박 면접으로 할래"),
            ("토스", "Salesforce 개발자", "기술 면접으로 할게요")]


def answer_once(conn, graph, thread_id):
    """그 세션의 지금 질문에 맞춘 성의 있는 답변을 보내 한 라운드를 진행합니다."""
    values = graph.get_state(config(thread_id)).values
    text = llm.invoke(ANSWER_PROMPT.format(company=values["company"], job=values["job"],
                                           question=values["questions"][-1])).content
    send_message(conn, graph, thread_id, text)


def show(title):
    """새 연결로 세션 목록 테이블과 각 세션의 저장된 상태를 보입니다."""
    conn = open_db()
    graph = load_graph(conn)
    print(f"[{title}] 새 연결")
    print("  sessions 테이블:", conn.execute("SELECT thread_id, company, job, interviewer, created_at FROM sessions").fetchall())
    for s in list_sessions(conn, graph):
        print(f"  {s['company']} · {s['job']} · {s['interviewer']} · 라운드 {s['round']}/5 · 점수 {s['scores']} · {s['created_at']}")
    conn.close()
    print()


if __name__ == "__main__":
    for path in (DB, DB.with_name("checkpoint.db-wal"), DB.with_name("checkpoint.db-shm")):
        path.unlink(missing_ok=True)

    conn = open_db()
    graph = load_graph(conn)
    ids = []
    for company, job, pick in SESSIONS:
        thread_id = create_session(conn, graph, company, job)
        ids.append(thread_id)
        send_message(conn, graph, thread_id, pick)  # 면접관 고르기와 라운드 1 질문
        answer_once(conn, graph, thread_id)          # 라운드 1 답변 → 라운드 2 질문
        answer_once(conn, graph, thread_id)          # 라운드 2 답변 → 라운드 3 질문
        print(f"진행함: {company} / {job} (thread_id {thread_id})")
    conn.close()
    print()
    show("두 세션을 두 라운드씩 진행한 뒤")

    conn = open_db()
    graph = load_graph(conn)
    answer_once(conn, graph, ids[0])  # 세션 1 만 라운드 3 답변
    conn.close()
    print(f"세션 1({SESSIONS[0][0]} / {SESSIONS[0][1]})만 한 라운드 더 진행함\n")
    show("세션 1 만 한 라운드 더 진행한 뒤")
