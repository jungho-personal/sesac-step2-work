"""2단계 응답·채점 확인: 같은 면접관으로 회사와 직무만 바꿔 첫 질문을 만들고, 한 질문에 성의 있는 답변과 '잘 모르겠습니다' 를 채점합니다.

이 폴더에서 실행합니다: uv run python step2_check_solar.py
"""

from langchain_upstage import ChatUpstage
from pydantic import BaseModel, Field

import interview_graph  # noqa: F401  저장소 맨 위 .env 를 읽습니다(load_env)

llm = ChatUpstage(model="solar-mini-4-5", base_url="https://api.upstage.ai/v1")

INTERVIEWER = "압박"
SESSIONS = [("업스테이지", "데이터 엔지니어"), ("토스", "Salesforce 개발자")]
QUESTION_PROMPT = ("너는 {company} {job} 신입 채용의 {interviewer} 면접관이다. "
                   "{interviewer} 면접관의 관점과 말투로 이 회사와 직무에 맞는 첫 면접 질문 하나만 한국어로 한다.")
ANSWER_PROMPT = "너는 {company} {job} 신입 지원자다. 아래 면접 질문에 구체적인 경험과 숫자를 들어 성의 있게 세 문장으로 답한다.\n질문: {question}"
GRADE_PROMPT = ("너는 {company} {job} 신입 채용의 {interviewer} 면접관이다. 아래 질문에 대한 지원자의 답변을 채점한다.\n"
                "질문: {question}\n답변: {answer}")


class Grade(BaseModel):
    """답변 하나의 채점 결과입니다."""

    score: int = Field(ge=1, le=5, description="답변 점수. 1(매우 부족)~5(매우 우수)")
    good: str = Field(description="답변에서 잘한 점")
    improve: str = Field(description="답변에서 고칠 점")


if __name__ == "__main__":
    questions = []
    print(f"[응답 확인] 면접관: {INTERVIEWER}\n")
    for company, job in SESSIONS:
        question = llm.invoke(QUESTION_PROMPT.format(company=company, job=job, interviewer=INTERVIEWER)).content
        questions.append((company, job, question))
        print(f"=== {company} / {job}\n{question}\n")

    company, job, question = questions[0]
    good_answer = llm.invoke(ANSWER_PROMPT.format(company=company, job=job, question=question)).content
    grader = llm.with_structured_output(Grade)
    print(f"[채점 확인] {company} / {job} / 질문: {question}\n")
    for answer in (good_answer, "잘 모르겠습니다"):
        grade = grader.invoke(GRADE_PROMPT.format(company=company, job=job, interviewer=INTERVIEWER,
                                                  question=question, answer=answer))
        print(f"=== 답변: {answer}\n{grade!r}\n")
