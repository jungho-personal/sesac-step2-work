"""3단계 결과 확인: 면접관을 고르고 답변 다섯 개를 보내 끝까지 돌리며, 턴마다 지난 노드와 라운드, 마지막에 결과 리포트를 보입니다.

이 폴더에서 실행합니다: uv run python step3_check_graph.py
중간에 결과 요청과 라운드 묻기를, 끝난 뒤에 답변과 면접관 바꾸기를 넣어 특수한 경우도 봅니다.
성의 있는 답변은 2단계처럼 그래프가 낸 질문에 맞춰 Solar 가 만듭니다.
"""

from interview_graph import HERE, llm
from step1_check_graph import graph, run_turn
from step2_check_solar import ANSWER_PROMPT

ANSWER = None  # 이 자리에 그래프가 낸 질문에 맞춘 성의 있는 답변을 만들어 넣습니다
TURNS = ["압박 면접으로 할래",
         ANSWER,                       # 라운드 1 답변
         "결과 보여 줘",               # 5라운드 전 결과 요청
         "지금 몇 라운드야?",          # 진행 중 잡담
         ANSWER,                       # 라운드 2 답변
         "잘 모르겠습니다",            # 라운드 3 답변
         ANSWER,                       # 라운드 4 답변
         ANSWER,                       # 라운드 5 답변 → 결과 리포트
         "추가로 말씀드리면 SQL 튜닝도 공부했습니다",  # 끝난 뒤 답변
         "면접관 바꿔 줘",             # 끝난 뒤 면접관 바꾸기
         "결과 보여 줘"]               # 끝난 뒤 결과 요청 → 저장된 리포트

if __name__ == "__main__":
    state = {"messages": [], "company": "업스테이지", "job": "데이터 엔지니어", "interviewer": None,
             "input_type": None, "jev_probs": None, "round": 0, "questions": [], "scores": [], "report": None}
    print(f"회사: {state['company']} / 직무: {state['job']}\n")
    for text in TURNS:
        if text is ANSWER:
            text = llm.invoke(ANSWER_PROMPT.format(company=state["company"], job=state["job"],
                                                   question=state["questions"][-1])).content
        before = len(state["messages"]) + 1
        visited, state = run_turn(state, text)
        print(f"=== 내 말: {text[:60]}{'…' if len(text) > 60 else ''}")
        print("  지난 노드:", " → ".join(node for node, _ in visited), f"(유형={state['input_type']})")
        print(f"  라운드: {state['round']}  점수: {[s['score'] for s in state['scores']]}")
        for message in state["messages"][before:]:
            if not message.content.startswith("[결과 리포트]"):
                print(f"  새 메시지: {message.content[:150]}{'…' if len(message.content) > 150 else ''}")
            else:
                print("  새 메시지: [결과 리포트] (아래 전문)")
        print()

    print("[다섯 질문]")
    for record in state["scores"]:
        print(f"  {record['round']}. {record['question']}")
    report_messages = [m.content.split("\n\n")[0] for m in state["messages"] if m.content.startswith("[결과 리포트]")]
    print(f"\n[결과 리포트 전문]\n{report_messages[0]}")
    print(f"\n리포트를 보인 횟수: {len(report_messages)}  모두 같은 리포트인가: {len(set(report_messages)) == 1}")
    print(f"리포트 총점: {state['report']['total']}  라운드 점수를 직접 더한 값: {sum(s['score'] for s in state['scores'])}")

    drawing = graph.get_graph()
    (HERE / "outputs" / "03_graph.mmd").write_text(drawing.draw_mermaid(), encoding="utf-8")
    try:
        drawing.draw_mermaid_png(output_file_path=str(HERE / "outputs" / "03_graph.png"))
        print("구조 그림: outputs/03_graph.png, outputs/03_graph.mmd")
    except Exception as error:  # mermaid.ink 에 닿지 못하면 글로 된 그림만 남깁니다
        print(f"PNG 저장 실패({error.__class__.__name__}). outputs/03_graph.mmd 만 저장")
