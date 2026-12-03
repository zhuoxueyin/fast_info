"""
fastInfo · 订阅 NL 解析 · 规则层回归测试
=============================================
覆盖用户报告的两个 bug:
  Bug A:「每天12点给我发新能源越野车」→ 定时任务跑成早上 9 点
  Bug B:时间词(「12点」「每天」)被拆进 keywords

根因:LLM 限流(rate limit)→ 走 fallback → 旧 fallback 的 cron 硬编码
      "0 9 * * *",keywords 用整句正则切分。

本文件测的是**纯规则层**(无 MongoDB / 无 LLM 依赖),是唯一时间真相源。
"""
import importlib.util
from pathlib import Path

import pytest

# 直接加载 nl_rules 模块(避免 import subscription 触发 motor/mongo 依赖)
_SRC = Path(__file__).resolve().parent.parent / "src" / "subscription" / "nl_rules.py"
_spec = importlib.util.spec_from_file_location("nl_rules", _SRC)
nl_rules = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nl_rules)


# ============================================================
# Bug A · 时间解析
# ============================================================

class TestDailyTimeParsing:
    """「每天 N 点」必须解析成北京时间 N 点 → UTC (N-8)%24。"""

    @pytest.mark.parametrize("nl,expected_cst", [
        ("每天12点给我发新能源越野车", 12),
        ("每天 12 点推送汽车资讯", 12),
        ("每天9点给我推送今日热点汇总", 9),
        ("每天0点凌晨要闻", 0),
        ("每天23点深夜热点", 23),
    ])
    def test_daily_hour(self, nl, expected_cst):
        assert nl_rules.parse_daily_time(nl) == (expected_cst, 0)

    def test_daily_with_minute(self):
        assert nl_rules.parse_daily_time("每天12:30给我发新能源越野车") == (12, 30)
        assert nl_rules.parse_daily_time("每天12点30分发车讯") == (12, 30)

    def test_daily_half_hour(self):
        assert nl_rules.parse_daily_time("每天12点半发车讯") == (12, 30)

    def test_period_adjust(self):
        """下午/晚上 时段要 +12 小时。"""
        assert nl_rules.parse_daily_time("每天下午3点发汽车新闻") == (15, 0)
        assert nl_rules.parse_daily_time("每天晚上8点推送新能源汽车资讯") == (20, 0)
        assert nl_rules.parse_daily_time("每天早上8点发车讯") == (8, 0)
        assert nl_rules.parse_daily_time("每天中午12点发车讯") == (12, 0)

    def test_chinese_numeral(self):
        assert nl_rules.parse_daily_time("每天十二点发车讯") == (12, 0)

    def test_not_daily_returns_none(self):
        assert nl_rules.parse_daily_time("关注 AI 大模型进展") is None
        assert nl_rules.parse_daily_time("每30分钟关注特斯拉") is None


class TestIntervalParsing:
    """「每隔 N 小时/分钟」必须解析成 interval_min。"""

    @pytest.mark.parametrize("nl,expected_min", [
        ("每隔6小时发送一个热门资讯", 360),
        ("每隔 30 分钟关注特斯拉", 30),
        ("每30分钟关注一下特斯拉", 30),
        ("每小时发一次车讯", 60),
    ])
    def test_interval(self, nl, expected_min):
        assert nl_rules.parse_interval_minutes(nl) == expected_min

    def test_realtime(self):
        assert nl_rules.parse_interval_minutes("实时推送科技热点") == 5

    def test_daily_not_interval(self):
        assert nl_rules.parse_interval_minutes("每天12点给我发新能源越野车") is None


class TestWeeklyParsing:
    """「每周X N 点」→ cron dow(0=周日)。"""

    def test_weekly(self):
        # 周三下午3点 → 北京 15 点 → UTC 7 点 → cron dow: 周三=3
        assert nl_rules.parse_weekly_time("每周三下午3点发一次周报") == (2, 15, 0)

    def test_weekly_cron_dow(self):
        p = {"cron_expr": "0 9 * * *", "interval_min": 0}
        nl_rules.apply_nl_schedule_rules(p, "每周三下午3点发一次周报", force=True)
        # Python weekday 周三=2 → cron dow=3
        assert p["cron_expr"] == "0 7 * * 3"
        assert p["interval_min"] == 0


# ============================================================
# 核心契约:apply_nl_schedule_rules
# ============================================================

class TestScheduleRules:
    """fallback 路径(cron 默认 "0 9 * * *")必须被规则纠正。"""

    def test_user_report_case_daily_12pm(self):
        """用户原报告:每天12点 → 不能是 9 点。"""
        p = {"cron_expr": "0 9 * * *", "interval_min": 0, "keywords": []}
        nl_rules.apply_nl_schedule_rules(
            p, "订阅周刊，每天12点给我发新能源越野车", force=True
        )
        assert p["cron_expr"] == "0 4 * * *", f"北京12点 = UTC 4点,got {p['cron_expr']}"
        assert p["interval_min"] == 0

    def test_llm_default_cron_gets_corrected(self):
        """LLM 返回默认 9 点(没理解用户说的12点)→ 必须被纠正。"""
        p = {"cron_expr": "0 9 * * *", "interval_min": 0, "keywords": []}
        nl_rules.apply_nl_schedule_rules(p, "每天12点发新能源越野车", force=False)
        assert p["cron_expr"] == "0 4 * * *"

    def test_interval_overrides_daily(self):
        """「每隔6小时」比「每天」更具体 → interval 优先。"""
        p = {"cron_expr": "0 9 * * *", "interval_min": 0, "keywords": []}
        nl_rules.apply_nl_schedule_rules(p, "每天每隔6小时发一次热门资讯", force=True)
        assert p["interval_min"] == 360
        assert p["cron_expr"] == "* * * * *"

    def test_no_schedule_leaves_untouched(self):
        """没提时间 → 不动 cron(不猜)。"""
        p = {"cron_expr": "0 9 * * *", "interval_min": 0, "keywords": []}
        nl_rules.apply_nl_schedule_rules(p, "关注 AI 大模型最新进展", force=True)
        assert p["cron_expr"] == "0 9 * * *"
        assert p["interval_min"] == 0


# ============================================================
# Bug B · 关键词拆词
# ============================================================

class TestKeywordExtraction:
    """时间词/动作词不能进 keywords。"""

    def test_entities_by_rule(self):
        kws = nl_rules.extract_entities_by_rule("订阅周刊，每天12点给我发新能源越野车")
        assert "新能源越野车" in kws, f"got {kws}"
        # 时间/动作词不能出现
        for bad in ("每天12点", "给我发", "每天", "订阅周刊"):
            assert bad not in kws, f"不该出现 {bad}: {kws}"

    def test_no_action_verb_prefix(self):
        """「发新能源越野车」不能带「发」字。"""
        kws = nl_rules.extract_entities_by_rule("每天12点给我发新能源越野车")
        assert all(not k.startswith("发") for k in kws), f"got {kws}"

    def test_clean_keywords_drops_time_words(self):
        cleaned = nl_rules.clean_keywords_by_rule(
            ["每天12点", "给我发", "新能源越野车", "新能源SUV"],
            "订阅周刊，每天12点给我发新能源越野车",
        )
        assert cleaned == ["新能源越野车", "新能源SUV"], f"got {cleaned}"

    def test_clean_keywords_keeps_normal_aliases(self):
        """正常别名不能被误伤。"""
        cleaned = nl_rules.clean_keywords_by_rule(
            ["王力宏", "Wang Leehom", "Leehom Wang"],
            "每天9点给我推送王力宏最新消息",
        )
        assert set(cleaned) == {"王力宏", "Wang Leehom", "Leehom Wang"}

    def test_entities_keeps_english(self):
        kws = nl_rules.extract_entities_by_rule("关注 GPT 和 Claude 的进展")
        assert any("GPT" in k for k in kws), f"got {kws}"
        assert any("Claude" in k for k in kws), f"got {kws}"


# ============================================================
# 时区往返
# ============================================================

class TestTimezoneRoundTrip:
    def test_cst_utc_roundtrip(self):
        for h in range(24):
            assert nl_rules.utc_hour_to_cst_hour(nl_rules.cst_hour_to_utc_hour(h)) == h

    @pytest.mark.parametrize("cst_hour,utc_hour", [
        (12, 4), (9, 1), (0, 16), (23, 15), (8, 0),
    ])
    def test_known_values(self, cst_hour, utc_hour):
        assert nl_rules.cst_hour_to_utc_hour(cst_hour) == utc_hour
        assert nl_rules.utc_hour_to_cst_hour(utc_hour) == cst_hour
