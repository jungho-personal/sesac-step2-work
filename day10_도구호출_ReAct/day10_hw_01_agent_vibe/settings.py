"""과제 폴더 위쪽의 .env 들을 파일 위치 기준으로 읽습니다."""

import os
from pathlib import Path

from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent  # 이 과제 폴더


def load_env():
    """저장소 맨 위, 내작업, 10일차 폴더, 과제 폴더의 .env 를 차례로 읽어 환경 변수에 넣습니다."""
    for folder in (HERE.parents[2], HERE.parents[1], HERE.parent, HERE):
        if (folder / ".env").exists():
            for key, value in dotenv_values(folder / ".env").items():
                if value:  # 빈 값은 건너뛰어, 같은 키는 가까운 폴더의 값이 남습니다
                    os.environ[key] = value
