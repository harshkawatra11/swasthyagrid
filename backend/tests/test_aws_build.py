import json
from pathlib import Path

from app.core.config import Settings
from app.llm.client import ChatResult, LlmProvider
from app.llm.router import build_providers
from app.logistics.store import S3MirroredStateStore


def _settings(**kw):
    base = {"_env_file": None, "gemini_api_key": None, "sarvam_api_key": None, "evon_base_url": None}
    base.update(kw)
    return Settings(**base)


def test_bedrock_first_when_primary():
    s = _settings(bedrock_enabled=True, bedrock_api_key="k", llm_primary="bedrock", gemini_api_key="g")
    names = [p.name for p in build_providers(s)]
    assert names[0] == "bedrock" and "gemini" in names


def test_bedrock_absent_by_default():
    assert all(p.name != "bedrock" for p in build_providers(_settings(gemini_api_key="g")))


def test_token_fn_sets_bearer():
    p = LlmProvider(name="bedrock", label="b", base_url="https://x/v1", model="m", token_fn=lambda: "tok")
    assert p.headers()["authorization"] == "Bearer tok"


class FakeS3:
    def __init__(self):
        self.objects, self.puts, self.deleted = {}, 0, 0

    def get_object(self, Bucket, Key):
        if Key not in self.objects:
            raise KeyError(Key)
        data = self.objects[Key]

        class B:
            def read(self_inner):
                return data

        return {"Body": B()}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[Key] = Body
        self.puts += 1

    def delete_object(self, Bucket, Key):
        self.objects.pop(Key, None)
        self.deleted += 1


class FakeState:
    def model_dump_json(self):
        return json.dumps({"schema_version": 0})


def test_s3_mirror_throttles_and_restores(tmp_path: Path):
    t = [0.0]
    s3 = FakeS3()
    st = S3MirroredStateStore(tmp_path / "a" / "state.json", "b", client=s3, min_interval_s=30, clock=lambda: t[0])
    st.save(FakeState())
    st.save(FakeState())
    assert s3.puts == 1
    t[0] = 31.0
    st.save(FakeState())
    assert s3.puts == 2
    st2 = S3MirroredStateStore(tmp_path / "b" / "state.json", "b", client=s3)
    st2.load()  # schema mismatch returns None, but the file must have been restored first
    assert (tmp_path / "b").exists()


class FakeRouter:
    configured = True

    def __init__(self):
        self.calls = 0

    def complete_sync(self, **kw):
        self.calls += 1
        if self.calls == 1:
            return ChatResult(content="", tool_calls=[{"id": "c1", "type": "function", "function": {"name": "nope", "arguments": "{}"}}], finish_reason="tool_calls"), None
        return ChatResult(content="Kota-4 is critical.", tool_calls=None, finish_reason="stop"), None


def test_health_agent_router_loop():
    from app.agents.health_agent import HealthAgent
    from app.api import deps

    agent = HealthAgent(_settings(bedrock_enabled=True, bedrock_api_key="k", llm_primary="bedrock"),
                        deps.get_district_service(), deps.get_forecast_service(), deps.get_recommendation_service(),
                        router=FakeRouter())
    out = agent.ask("Which PHC is critical?")
    assert out["answer"] == "Kota-4 is critical." and out["tool_calls"] == ["nope"]
