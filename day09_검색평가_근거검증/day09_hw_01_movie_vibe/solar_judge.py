"""DeepEval 이 Solar 를 부르도록 감싼 모델. 4단계 후보 생성과 5단계, 9단계 평가에서 함께 씁니다.

solar-pro-4 로 부르고, 답의 JSON 이 깨지면 그 요청만 solar-mini-4-5 로 다시 묻습니다.
"""

import asyncio
import os

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")  # DeepEval 이 사용 통계를 밖으로 보내지 않게 합니다

from deepeval.models import DeepEvalBaseLLM
from langchain_upstage import ChatUpstage

from step2_store import load_env

WAITS = [5, 10, 20, 40]  # 요청 한도(429)에 걸렸을 때 차례로 기다릴 초
MAX_CONCURRENT = 5  # 동시에 보내는 요청 수의 상한


class SolarJudge(DeepEvalBaseLLM):
    """DeepEval 에 넘기는 Solar 모델."""

    def __init__(self):
        load_env()
        self.pro, self.mini = [ChatUpstage(model=name, base_url="https://api.upstage.ai/v1", temperature=0)
                               for name in ("solar-pro-4", "solar-mini-4-5")]
        self.limit = asyncio.Semaphore(MAX_CONCURRENT)  # evaluate 를 부를 때마다 이 클래스를 새로 만들어 씁니다

    def load_model(self):
        return self.pro

    def get_model_name(self):
        return "solar-pro-4"

    async def _ask(self, runnable, prompt):
        """요청을 보냅니다. 요청 한도에 걸리면 기다렸다 다시 보냅니다."""
        for wait in WAITS + [None]:
            try:
                async with self.limit:
                    return await runnable.ainvoke(prompt)
            except Exception as error:
                if wait is None or "429" not in str(error):
                    raise
                await asyncio.sleep(wait)

    async def a_generate(self, prompt, schema=None):
        """schema 가 없으면 글을, 있으면 그 모양의 값을 돌려줍니다."""
        if schema is None:
            return (await self._ask(self.pro, prompt)).content
        for model in (self.pro, self.mini, self.mini):  # JSON 이 깨지면 solar-mini-4-5 로 두 번까지 다시 묻습니다
            result = await self._ask(model.with_structured_output(schema, include_raw=True), prompt)
            if result["parsed"] is not None:
                return result["parsed"]
        raise ValueError("판정 JSON 을 세 번 모두 읽지 못했습니다.")

    def generate(self, prompt, schema=None):
        return asyncio.run(self.a_generate(prompt, schema))
