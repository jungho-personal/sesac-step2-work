"""1단계 분류 확인: README 의 1단계 유형 목록과 면접관 셋을 Jev Choice 로 골라 선택지와 확률을 그대로 보입니다.

이 폴더에서 실행합니다: uv run python step1_check_choice.py
"""

import os
import re
from pathlib import Path

from dotenv import dotenv_values
from langchain_typesafe import Choice, TypeSafeClassifier

HERE = Path(__file__).resolve().parent  # 이 과제 폴더


def load_env():
    """이 폴더에서 위로 올라가며 저장소 맨 위(.env 와 pyproject.toml 이 함께 있는 폴더)의 .env 를 읽어 환경 변수로 둡니다."""
    folders = [HERE, *HERE.parents]
    tops = [folder for folder in folders if (folder / ".env").is_file() and (folder / "pyproject.toml").is_file()]
    nearest = [folder for folder in folders if (folder / ".env").is_file()]
    for folder in (tops or nearest)[:1]:
        for key, value in dotenv_values(folder / ".env").items():
            if value:
                os.environ[key] = value


def read_types():
    """README 의 1단계 유형 목록에서 유형 이름과 정의를 읽어 {이름: 정의} 로 돌려줍니다."""
    text = (HERE / "README.md").read_text(encoding="utf-8")
    pattern = r"^\d+\. 유형 이름:[ \t]*(.+?)\s*\n[ \t]*- 정의:[ \t]*(.+?)\s*$"
    return {name: definition for name, definition in re.findall(pattern, text, flags=re.MULTILINE)}


load_env()
if not read_types():
    raise SystemExit("README 의 1단계 유형 목록에 유형 이름과 정의를 먼저 적어 주세요.")
jev = TypeSafeClassifier(model="jev", api_key=os.getenv("TIMELY_API_KEY"), base_url="https://api.timelyrouter.ai")

QUESTIONS = {
    "input_type": Choice(instructions="면접 롤플레잉 앱에서 지원자가 한 이번 말은 어떤 유형인가?",
                         criteria=read_types()),
    "interviewer": Choice(instructions="지원자가 이번 말로 고른 면접관은 누구인가?",
                          criteria={"기술": "직무 지식과 문제 해결 경험을 깊게 묻는 기술 면접관",
                                    "인성": "가치관, 협업, 갈등 경험을 묻는 인성 면접관",
                                    "압박": "답변의 허점을 몰아붙이며 침착함을 보는 압박 면접관"}),
}
SENTENCES = ["압박 면접으로 할래", "잘 모르겠습니다", "결과 보여 줘", "오늘 날씨 어때"]

if __name__ == "__main__":
    print("README 유형 목록:", QUESTIONS["input_type"].criteria, "\n")
    for sentence in SENTENCES:
        result = jev.invoke({"state": sentence, "questions": QUESTIONS})
        print(f"=== 내 말: {sentence}")
        for key in QUESTIONS:
            print(f"  [{key}] {result.choices[key]!r}")
        print()
