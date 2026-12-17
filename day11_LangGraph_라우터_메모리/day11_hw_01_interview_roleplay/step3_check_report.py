"""3단계 응답 확인: 2단계 채점 결과 둘에 같은 꼴의 예시 셋을 더한 다섯 개를 회사, 직무와 함께 Solar 에 주고 리포트를 구조화 출력으로 받습니다.

이 폴더에서 실행합니다: uv run python step3_check_report.py
"""

from pydantic import BaseModel, Field

from interview_graph import llm

COMPANY, JOB, INTERVIEWER = "업스테이지", "데이터 엔지니어", "압박"
SCORES = [
    # 2단계 결과 확인에서 받은 채점 결과 둘
    {"round": 1, "question": "파이프라인 장애 원인을 분석할 때, 로그와 지표에서 무엇을 먼저 확인하겠습니까?",
     "score": 5, "good": "배포·설정 변경 이력과 파이프라인 상태를 먼저 확인해 범위와 시점을 좁히고, 로그와 지표를 대조해 유입 중단인지 처리 실패인지 구분한 점이 구체적입니다.",
     "improve": "확인 순서를 더 명확히 우선순위화하고, 어떤 지표가 어떤 신호를 주는지 판단 기준을 조금 더 제시하면 설득력이 높아집니다."},
    {"round": 2, "question": "신규 데이터 파이프라인을 처음 맡았을 때, 스키마 변경이나 데이터 품질 문제를 어떻게 감지하고 대응하겠습니까?",
     "score": 1, "good": "없음",
     "improve": "\"잘 모르겠습니다\"로만 답해 스키마 변경·데이터 품질 감지 및 대응 방안에 대한 어떤 내용도 제시하지 않았습니다."},
    # 같은 꼴로 더한 예시 셋
    {"round": 3, "question": "오케스트레이션 작업에서 상류 작업이 끝나기 전에 다음 단계가 실행되는 상황을 막으려면 어떤 조건과 제어를 두시겠습니까?",
     "score": 3, "good": "Airflow 의 태스크 의존성과 센서를 언급해 기본적인 제어 방법을 알고 있음을 보였습니다.",
     "improve": "실패나 지연 시 재시도, 타임아웃, 알림을 어떻게 둘지 구체적인 설정 예가 없어 실무 적용이 막연합니다."},
    {"round": 4, "question": "분석가가 같은 지표를 서로 다르게 계산해 보고서 숫자가 맞지 않는다면 데이터 엔지니어로서 어떻게 정리하겠습니까?",
     "score": 2, "good": "분석가와 먼저 이야기해 보겠다는 협업 태도를 보였습니다.",
     "improve": "지표 정의를 한곳에 모으는 방법(공용 마트, 지표 정의 문서 등)이나 검증 절차를 말하지 않아 해결책이 없습니다."},
    {"round": 5, "question": "업스테이지에서 데이터 엔지니어로 일하고 싶은 이유를 회사의 데이터 활용 방식과 연결해 말해 보세요.",
     "score": 4, "good": "문서 AI 제품에서 쌓이는 비정형 데이터를 정제해 모델 학습에 쓰는 흐름을 짚어 회사와 직무를 연결했습니다.",
     "improve": "그 흐름에서 본인이 기여할 구체적인 기술이나 경험을 한 가지 더 들면 지원 동기가 더 단단해집니다."},
]
REPORT_PROMPT = """너는 {company} {job} 신입 채용의 {interviewer} 면접관이다. 5라운드 면접의 채점 결과를 보고 결과 리포트를 쓴다.

[채점 결과]
{scores}"""


class Report(BaseModel):
    """5라운드 면접의 결과 리포트입니다. 총점은 코드로 계산하므로 두지 않습니다."""

    strengths: list[str] = Field(description="채점 결과에서 드러난 강점")
    weaknesses: list[str] = Field(description="채점 결과에서 드러난 약점")
    next_practice: list[str] = Field(description="다음에 연습할 것")


if __name__ == "__main__":
    lines = "\n".join(f"- 라운드 {s['round']} ({s['score']}점) 질문: {s['question']}\n  잘한 점: {s['good']}\n  고칠 점: {s['improve']}"
                      for s in SCORES)
    report = llm.with_structured_output(Report).invoke(
        REPORT_PROMPT.format(company=COMPANY, job=JOB, interviewer=INTERVIEWER, scores=lines))
    print(f"{COMPANY} / {JOB} / {INTERVIEWER}")
    print("라운드 점수:", [s["score"] for s in SCORES], " 총점(코드):", sum(s["score"] for s in SCORES), "/ 25\n")
    print(repr(report), "\n")
    for name in ("strengths", "weaknesses", "next_practice"):
        print(f"[{name}]")
        for item in getattr(report, name):
            print(f"  - {item}")
