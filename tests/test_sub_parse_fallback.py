"""
fastInfo · 订阅解析 · 集成回归测试(模拟 LLM 限流)
=====================================================
用户报告的 bug 场景:LLM 限流 → fallback → 「每天12点」跑成 9 点 + 关键词全是时间词残渣。

本测试**不依赖 MongoDB / 不真的调 LLM**:monkeypatch `ModelRegistry.get` 让
`nl_parse` 组抛异常,模拟 rate limit。

需要 motor/pymongo 等依赖(import subscription 会拉 storage.mongo_writer)。
"""
import pytest

pytest.importorskip("motor")
pytest.importorskip("pymongo")

from subscription import parse_nl_to_subscription  # noqa: E402


@pytest.fixture
def llm_rate_limited(monkeypatch):
    """让 nl_parse 组抛异常,模拟 LLM 限流。"""
    import llm.model_registry as mr

    class _Boom:
        async def chat(self, *a, **k):
            raise RuntimeError("rate limit")

    _orig_get = mr.ModelRegistry.get

    def fake_get(self, name):
        if name == "nl_parse":
            return _Boom()
        return _orig_get(self, name)

    monkeypatch.setattr(mr.ModelRegistry, "get", fake_get)
    return True


class TestFallbackScheduleNotNineAm:
    """核心契约:LLM 挂掉时,fallback 也必须按用户说的时间跑。"""

    @pytest.mark.asyncio
    async def test_daily_12pm_not_9am(self, llm_rate_limited):
        """用户原报告:「每天12点给我发新能源越野车」。"""
        sub = await parse_nl_to_subscription(
            "订阅周刊，每天12点给我发新能源越野车", user_id="test"
        )
        # 北京 12 点 = UTC 4 点
        assert sub["cron_expr"] == "0 4 * * *", (
            f"应该跑北京12点(UTC 4点),got {sub['cron_expr']}"
        )
        assert sub["interval_min"] == 0

    @pytest.mark.asyncio
    async def test_daily_9pm(self, llm_rate_limited):
        sub = await parse_nl_to_subscription("每天晚上8点推送新能源汽车资讯", user_id="test")
        assert sub["cron_expr"] == "0 12 * * *"  # 北京 20 点 = UTC 12 点

    @pytest.mark.asyncio
    async def test_interval_preserved(self, llm_rate_limited):
        sub = await parse_nl_to_subscription(
            "每隔6小时发送一个热门资讯 覆盖AI 游戏 娱乐", user_id="test"
        )
        assert sub["interval_min"] == 360
        assert sub["cron_expr"] == "* * * * *"


class TestFallbackKeywordsClean:
    """关键词不能含时间词/动作词。"""

    @pytest.mark.asyncio
    async def test_no_time_words_in_keywords(self, llm_rate_limited):
        sub = await parse_nl_to_subscription(
            "订阅周刊，每天12点给我发新能源越野车", user_id="test"
        )
        kws = sub["keywords"]
        assert "新能源越野车" in kws, f"实体词丢了: {kws}"
        for bad in ("每天12点", "给我发", "每天", "12点"):
            assert bad not in kws, f"不该出现 {bad}: {kws}"

    @pytest.mark.asyncio
    async def test_no_garbage_fragments(self, llm_rate_limited):
        """不能切出「新能源汽」「源汽车资」这种碎片。"""
        sub = await parse_nl_to_subscription(
            "每天晚上8点推送新能源汽车资讯", user_id="test"
        )
        kws = sub["keywords"]
        assert kws == ["新能源汽车资讯"], f"got {kws}"


class TestFallbackMatchesLlmPath:
    """fallback 路径和 LLM 路径的时间结果必须一致(行为不漂移)。"""

    @pytest.mark.asyncio
    async def test_same_cron_as_llm_path(self, llm_rate_limited, monkeypatch):
        import llm.model_registry as mr

        nl = "每天12点给我发新能源越野车"

        # 1) LLM 限流 → fallback
        sub_fallback = await parse_nl_to_subscription(nl, user_id="test")

        # 2) LLM 返回标准结果(北京 12 点 = UTC 4 点)
        class _OK:
            async def chat(self, *a, **k):
                return {
                    "choices": [{
                        "message": {"content": (
                            '{"title":"新能源越野车",'
                            '"keywords":["新能源越野车"],'
                            '"categories_l1":["汽车"],'
                            '"cron_expr":"0 4 * * *",'
                            '"interval_min":0}'
                        )}
                    }]
                }

        _orig_get = mr.ModelRegistry.get

        def fake_get(self, name):
            if name == "nl_parse":
                return _OK()
            return _orig_get(self, name)

        monkeypatch.setattr(mr.ModelRegistry, "get", fake_get)
        sub_llm = await parse_nl_to_subscription(nl, user_id="test")

        assert sub_fallback["cron_expr"] == sub_llm["cron_expr"], (
            f"fallback={sub_fallback['cron_expr']} vs llm={sub_llm['cron_expr']}"
        )
        assert sub_fallback["cron_expr"] == "0 4 * * *"
