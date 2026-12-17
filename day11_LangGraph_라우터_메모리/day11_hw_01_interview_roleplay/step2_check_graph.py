"""2단계 결과 확인: 면접관을 고른 뒤 성의 있는 답변과 '잘 모르겠습니다' 를 차례로 보내 턴마다 지난 노드, 새 메시지, 라운드와 점수를 보입니다.

이 폴더에서 실행합니다: uv run python step2_check_graph.py
성의 있는 답변은 그래프가 낸 질문에 맞춰야 하므로 2단계 응답 확인의 지원자 프롬프트(ANSWER_PROMPT)로 Solar 가 만듭니다.
"""

from interview_graph import HERE, llm
from step1_check_graph import graph, run_turn
from step2_check_solar import ANSWER_PROMPT

if __name__ == "__main__":
    state = {"messages": [], "company": "업스테이지", "job": "데이터 엔지니어", "interviewer": None,
             "input_type": None, "jev_probs": None, "round": 0, "questions": [], "scores": []}
    print(f"회사: {state['company']} / 직무: {state['job']}\n")
    turns = ["압박 면접으로 할래", None, "잘 모르겠습니다"]  # None 자리에 성의 있는 답변을 만들어 넣습니다
    for text in turns:
        if text is None:
            text = llm.invoke(ANSWER_PROMPT.format(company=state["company"], job=state["job"],
                                                   question=state["questions"][-1])).content
        before = len(state["messages"]) + 1
        visited, state = run_turn(state, text)
        print(f"=== 내 말: {text}")
        print("  지난 노드:", " → ".join(node for node, _ in visited),
              f"(유형={state['input_type']})")
        for message in state["messages"][before:]:
            print(f"  새 메시지: {message.content}")
        print(f"  State 라운드: {state['round']}  점수: {[s['score'] for s in state['scores']]}\n")

    drawing = graph.get_graph()
    (HERE / "outputs" / "02_graph.mmd").write_text(drawing.draw_mermaid(), encoding="utf-8")
    try:
        drawing.draw_mermaid_png(output_file_path=str(HERE / "outputs" / "02_graph.png"))
        print("구조 그림: outputs/02_graph.png, outputs/02_graph.mmd")
    except Exception as error:  # mermaid.ink 에 닿지 못하면 글로 된 그림만 남깁니다
        print(f"PNG 저장 실패({error.__class__.__name__}). outputs/02_graph.mmd 만 저장")
