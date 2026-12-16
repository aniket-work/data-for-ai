"""DeepEval judge backed by the local OpenAI-compatible server (no cloud, no keys)."""
import json, os
from deepeval.models.base_model import DeepEvalBaseLLM
from .common import openai_clients, JUDGE_MODEL

TEMP = float(os.environ.get("JUDGE_TEMPERATURE", "0"))


def _schema_kw(schema):
    if schema is None:
        return {}
    return {"response_format": {"type": "json_schema", "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()}}}


class LocalJudge(DeepEvalBaseLLM):
    def __init__(self):
        self.sync, self.aio = openai_clients()
        super().__init__(JUDGE_MODEL)

    def load_model(self):
        return self.sync

    def get_model_name(self):
        return f"local {JUDGE_MODEL}"

    def _parse(self, r, schema):
        text = r.choices[0].message.content or ""
        return schema.model_validate_json(text) if schema else text

    def generate(self, prompt: str, schema=None, **_):
        r = self.sync.chat.completions.create(model=JUDGE_MODEL, messages=[{"role": "user", "content": prompt}],
                                              temperature=TEMP, max_tokens=1500, **_schema_kw(schema))
        return self._parse(r, schema)

    async def a_generate(self, prompt: str, schema=None, **_):
        r = await self.aio.chat.completions.create(model=JUDGE_MODEL, messages=[{"role": "user", "content": prompt}],
                                                   temperature=TEMP, max_tokens=1500, **_schema_kw(schema))
        return self._parse(r, schema)
