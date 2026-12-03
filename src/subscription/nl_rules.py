"""
fastInfo · 订阅 NL 规则解析器
=================================
为什么需要这个模块:
    `parse_nl_to_subscription` 依赖 LLM 解析自然语言订阅描述。但 LLM 会限流
    (rate limit)、超时、返回坏 JSON —— 这时走 fallback。**旧 fallback 是死的**:
      - cron_expr 硬编码 "0 9 * * *"  → 用户说「每天12点」也跑成早上9点
      - keywords 用 `re.findall(r"[\\u4e00-\\u9fffA-Za-z0-9]+", nl)` → 把
        「订阅周刊,每天12点给我发新能源越野车」整串当关键词,时间词被拆出来
    所以「LLM 挂一次 → 用户看到 9 点 + 一堆垃圾词」。

本模块提供**纯规则**的确定性解析(不依赖任何模型):
    - 时间:「每天12点」「每天 12:30」「每周三下午3点」「每天早上8点」
    - 间隔:「每隔6小时」「每30分钟」「实时」
    - 关键词:剥掉时间/频率/动作等修饰词,只留实体

设计原则(对齐 AGENTS.md P1/P2):
    - 单一真实源:规则解析结果由 `apply_nl_schedule_rules` 统一校正,
      LLM 路径和 fallback 路径都走它 → 行为一致,不会出现「有时对有时错」。
    - 不猜:解析不出就返回 None,调用方保留原值。
"""
from __future__ import annotations

import re
from typing import Optional

# ============================================================
# 时区常量
# ============================================================
# fastInfo 全站 cron 语义统一为 **UTC**。用户口述时间按北京时间理解。
CST_OFFSET_HOURS = 8


def cst_hour_to_utc_hour(hour: int) -> int:
    """北京时间小时 → UTC 小时(0-23)。"""
    return (int(hour) - CST_OFFSET_HOURS) % 24


def utc_hour_to_cst_hour(hour: int) -> int:
    """UTC 小时 → 北京时间小时(0-23)。"""
    return (int(hour) + CST_OFFSET_HOURS) % 24


# ============================================================
# 关键词清洗
# ============================================================

# 时间/频率/动作/泛词 —— 这些绝不该出现在关键词里
_NOISE_WORDS: set[str] = {
    # 频率
    "每天", "每日", "每周", "每星期", "每晚", "每天早", "每天晚",
    "实时", "即时", "随时", "定期", "按时",
    # 动作
    "给我", "发给", "发送", "推送", "推送给我", "发我", "给我发", "订阅",
    "关注", "追踪", "跟踪", "盯一下", "盯着", "看下", "看看", "整理",
    # 时间单位/词
    "点", "钟", "分", "分钟", "小时", "刻钟", "上午", "下午", "晚上",
    "早上", "凌晨", "中午", "半夜", "今天", "明天", "后天",
    # 泛词
    "资讯", "新闻", "消息", "动态", "内容", "信息", "相关", "最新",
    "周刊", "日报", "简报", "汇总", "更新", "报道", "文章", "帖子",
    "帮我", "我要", "想看", "看一下", "有关", "关于", "的",
}

# 「每天12点」这类里的数字要跟单位一起剥,不能单独留「12」
_TIME_CHARS = re.compile(r"[0-9]")

# 英文停用词
_EN_NOISE: set[str] = {
    "the", "a", "an", "and", "or", "of", "to", "for", "me", "my",
    "news", "latest", "daily", "weekly", "update", "updates", "info",
    "please", "send", "push", "every", "day", "hour", "hours", "minute",
    "minutes", "at", "in", "on",
}


def _strip_schedule_phrases(nl: str) -> str:
    """从 NL 里剥掉时间/频率/动作短语,只留实体描述。"""
    text = nl or ""

    # 1) 剥「每天12点」「每周三下午3点」「每晚8点半」等时间表达
    text = re.sub(
        r"每(?:天|日|晚|周|星期|个月|月)(?:\s*[一二三四五六日天])?"
        r"(?:\s*(?:早上|早晨|上午|中午|下午|傍晚|晚上|夜里|凌晨))?"
        r"(?:\s*[0-9０-９一二三四五六七八九十两]{1,3}"
        r"(?:\s*[:：]\s*[0-9０-９]{1,2})?"
        r"\s*(?:点|时|：|:)?)?"
        r"(?:\s*(?:半|一刻|[0-9]{1,2}\s*分))?",
        " ",
        text,
    )
    # 2) 剥「每隔 6 小时」「每 30 分钟」「每2小时」
    text = re.sub(
        r"每(?:隔|个)?\s*[0-9０-９一二三四五六七八九十两]{1,4}"
        r"\s*(?:分钟|分|小时|钟头|刻钟|个小时|个小时)",
        " ",
        text,
    )
    # 3) 剥「实时」「每天」「每周」等裸频率词
    text = re.sub(r"每(?:天|日|晚|周|星期|个月|月)|实时|即时|随时|定期", " ", text)
    # 4) 剥动作短语(带后缀形式,「发新能源」这种动词粘在实体前的)
    text = re.sub(
        r"(?:帮我|给我|发我|发给|推送(?:给我)?|发送(?:给我)?|订阅|关注|追踪|跟踪|盯一下|盯着|整理|汇总|发|看)"
        r"(?:\s*(?:一下|下))?",
        " ",
        text,
    )
    # 5) 剥「最新」「相关」「有关」「关于」等修饰
    text = re.sub(r"最新|相关|有关|关于|的|了|吧|吗|呢|啊", " ", text)
    # 6) 剥标点
    text = re.sub(r"[,，。、;；:：!！?？~～\-—\s]+", " ", text)

    return text.strip()


def extract_entities_by_rule(nl: str, limit: int = 8) -> list[str]:
    """纯规则抽实体词 —— 不依赖 LLM,也不依赖分词库。

    与 `extract_core_terms` 的区别:那个函数会把整句 NL 当候选词
    (「订阅周刊,每天12点给我发新能源越野车」整串),结果里全是垃圾。
    这里先把时间/动作短语剥干净,再按中文连续段 + 英文词切。
    """
    text = _strip_schedule_phrases(nl or "")
    if not text:
        return []

    out: list[str] = []
    seen: set[str] = set()

    def _push(word: str) -> None:
        w = (word or "").strip()
        if not w or len(w) < 2:
            return
        low = w.lower()
        if low in _NOISE_WORDS or low in _EN_NOISE:
            return
        # 纯数字 / 带数字的时间残渣
        if _TIME_CHARS.search(w) and len(re.sub(r"[^0-9]", "", w)) == len(w):
            return
        if low in seen:
            return
        seen.add(low)
        out.append(w)

    # 中文连续段(2-12 字)
    for seg in re.findall(r"[\u4e00-\u9fff]{2,12}", text):
        _push(seg)
        # 长段再切子串:⚠️ 不要滑动切(会产生「新能源汽」「源汽车资」这种碎片)。
        #   只在段长 > 6 时,按 4 字对齐切一次(不重叠),且跳过已是子串的。
        if len(seg) > 6:
            for i in range(0, len(seg) - 3, 4):
                piece = seg[i:i + 4]
                # 子串已被更长的词覆盖 → 跳过(避免「新能源越野」和「新能源越野车」重复)
                if any(piece in kept for kept in out):
                    continue
                _push(piece)
    # 英文词
    for en in re.findall(r"[A-Za-z][A-Za-z0-9+.\-]{1,}", text):
        _push(en)

    return out[:limit]


# ============================================================
# 时间 / 间隔解析
# ============================================================

_CN_NUM = {
    "零": 0, "〇": 0, "一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}


def _parse_num(s: str) -> Optional[int]:
    """解析阿拉伯数字或中文数字(0-23 范围够用)。"""
    s = (s or "").strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    # 全角数字
    if s.translate(str.maketrans("０１２３４５６７８９", "0123456789")).isdigit():
        return int(s.translate(str.maketrans("０１２３４５６７８９", "0123456789")))
    # 中文数字(支持 十 / 十一 / 二十)
    if all(c in _CN_NUM for c in s) and s:
        if s == "十":
            return 10
        if "十" in s:
            left, _, right = s.partition("十")
            lv = _CN_NUM.get(left, 1) if left else 1
            rv = _CN_NUM.get(right, 0) if right else 0
            return lv * 10 + rv
        val = 0
        for c in s:
            val = val * 10 + _CN_NUM[c]
        return val
    return None


# 一天中的时段 → 小时修正(用户说「下午3点」= 15 点)
_PERIOD_ADJUST: list[tuple[str, int]] = [
    ("凌晨", 0), ("清晨", 0), ("早晨", 0), ("早上", 0), ("上午", 0),
    ("中午", 0), ("下午", 12), ("傍晚", 12), ("晚上", 12), ("夜里", 12), ("半夜", 12),
]


def parse_daily_time(nl: str) -> Optional[tuple[int, int]]:
    """从 NL 解析「每天 N 点[:MM]」→ (北京小时, 分钟)。解析不出返回 None。

    支持:
      每天12点 / 每天 12 点 / 每天12:30 / 每天12点30分 / 每天下午3点 / 每天晚上8点
    """
    text = (nl or "").replace("：", ":")
    # 必须有「每天/每日/每晚」这类日更语义
    if not re.search(r"每(?:天|日|晚)", text):
        return None

    # 分两段匹配:
    #   段1「12:30」  → hour=12, minute=30
    #   段2「12点30分」/「12点半」/「12点」 → hour=12, minute=30/30/0
    #   ⚠️ 「点」在 hour 和 minute 之间,所以 hour 组后面要允许可选的「点」,
    #      否则「12点30分」会因为「点」卡住而匹配不到 minute。
    pat = re.compile(
        r"每(?:天|日|晚)\s*"
        r"(?P<period>凌晨|清晨|早晨|早上|上午|中午|下午|傍晚|晚上|夜里|半夜)?\s*"
        r"(?P<hour>[0-9０-９]{1,2}|[一二两三四五六七八九十]{1,3})"
        r"(?:\s*[:：]\s*(?P<minute>[0-9０-９]{1,2}))"
        r"|"
        r"每(?:天|日|晚)\s*"
        r"(?P<period2>凌晨|清晨|早晨|早上|上午|中午|下午|傍晚|晚上|夜里|半夜)?\s*"
        r"(?P<hour2>[0-9０-９]{1,2}|[一二两三四五六七八九十]{1,3})\s*点"
        r"(?:\s*(?P<minute2>[0-9０-９]{1,2})\s*分)?"
        r"(?:\s*(?P<half>半))?"
        r"|"
        r"每(?:天|日|晚)\s*"
        r"(?P<period3>凌晨|清晨|早晨|早上|上午|中午|下午|傍晚|晚上|夜里|半夜)?\s*"
        r"(?P<hour3>[0-9０-９]{1,2}|[一二两三四五六七八九十]{1,3})\s*"
        r"(?:时|钟)(?![钟点])"
    )
    m = pat.search(text)
    if not m:
        return None

    g = m.groupdict()
    hour_raw = g.get("hour") or g.get("hour2") or g.get("hour3")
    period = g.get("period") or g.get("period2") or g.get("period3")
    hour = _parse_num(hour_raw or "")
    if hour is None:
        return None

    minute = 0
    if g.get("minute"):
        minute = _parse_num(g["minute"]) or 0
    elif g.get("minute2"):
        minute = _parse_num(g["minute2"]) or 0
    elif g.get("half"):
        minute = 30

    # 时段修正(下午3点 → 15 点)
    # ⚠️ period 可能落在三段中的任一段,要用 g(合并后的 groupdict),
    #    不能只取 m.group("period")(那是段1的组名,段2/段3 匹配时是 None)。
    period = g.get("period") or g.get("period2") or g.get("period3")
    if period:
        for p, adj in _PERIOD_ADJUST:
            if period.startswith(p):
                if adj and hour < 12:
                    hour += adj
                break

    if not (0 <= hour <= 23):
        return None
    if not (0 <= minute <= 59):
        return None
    return hour, minute


def parse_weekly_time(nl: str) -> Optional[tuple[int, int, int]]:
    """从 NL 解析「每周X N 点」→ (星期(0=周一..6=周日), 北京小时, 分钟)。

    注意:Python `weekday()` 0=周一,这里沿用;但 cron 的 dow 是 0=周日,
    所以转换放在调用方(``_dow_to_cron``)。
    """
    text = (nl or "").replace("：", ":")
    if "每周" not in text and "每星期" not in text and "每周" not in text:
        return None

    week_map = {
        "一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6,
    }
    m = re.search(r"每(?:周|星期)\s*([一二三四五六日天])", text)
    if not m:
        return None
    dow = week_map.get(m.group(1))
    if dow is None:
        return None

    # ⚠️ 必须把「每周三」整段替换成「每天」,不能只换「每周」——
    #    否则残留的「三」会被 parse_daily_time 当成小时(周三下午3点 → 小时=3)。
    daily_text = re.sub(r"每(?:周|星期)\s*[一二三四五六日天]", "每天", text)
    hm = parse_daily_time(daily_text)
    if hm is None:
        return None
    return dow, hm[0], hm[1]


def parse_interval_minutes(nl: str) -> Optional[int]:
    """从 NL 解析「每隔 N 小时/分钟」→ 分钟数。解析不出返回 None。

    「实时」「立即」→ 5 分钟(对应前端 realtime 档)。
    """
    text = nl or ""

    m = re.search(
        r"每(?:隔|个)?\s*([0-9０-９]{1,4}|[一二两三四五六七八九十]{1,4})\s*"
        r"(分钟|分|小时|钟头|刻钟|个小时)",
        text,
    )
    if m:
        n = _parse_num(m.group(1))
        if n is None or n <= 0:
            return None
        unit = m.group(2)
        if unit in ("分钟", "分"):
            return max(n, 1)
        # 小时 → 分钟,最低 10 分钟(和前端 :min="10" 对齐)
        return max(n * 60, 10)

    # 「每小时」→ 60 分钟(没有数字的情况)
    if re.search(r"每\s*(?:个)?\s*小时", text):
        return 60
    # 「每分钟」→ 1 分钟
    if re.search(r"每\s*(?:个)?\s*分钟", text):
        return 1

    if re.search(r"实时|即时|随时|立刻|马上", text):
        return 5

    return None


def _dow_to_cron(dow: int) -> int:
    """Python weekday(0=周一) → cron dow(0=周日)。"""
    return (dow + 1) % 7


# ============================================================
# 统一入口:校正 LLM / fallback 的解析结果
# ============================================================

def apply_nl_schedule_rules(
    parsed: dict,
    nl: str,
    *,
    force: bool = False,
) -> dict:
    """把 NL 里的时间/间隔信息强制写进 parsed。

    这是**唯一**的时间真相源:LLM 路径和 fallback 路径都调它,
    保证「LLM 限流」不会导致时间漂移。

    Args:
        parsed: 待校正的 dict(原地修改)
        nl: 原始自然语言
        force: True 时无条件覆盖 cron/interval;
               False 时只在「明显缺失」时才补(默认)

    Returns:
        原地修改后的 parsed
    """
    parsed = parsed if isinstance(parsed, dict) else {}
    nl = nl or ""

    interval_min = parse_interval_minutes(nl)
    weekly = parse_weekly_time(nl)
    daily = parse_daily_time(nl)

    # --- 1) 间隔模式优先(「每隔6小时」比「每天」更具体) ---
    if interval_min is not None:
        cur_interval = int(parsed.get("interval_min") or 0)
        # force 或 LLM 没给出有效间隔时,用规则值
        if force or cur_interval <= 0:
            parsed["interval_min"] = interval_min
            parsed["cron_expr"] = "* * * * *"
        return parsed

    # --- 2) 每天 N 点 ---
    if daily is not None:
        hour, minute = daily
        cur_cron = str(parsed.get("cron_expr") or "").strip()
        cur_interval = int(parsed.get("interval_min") or 0)
        # 只有在「LLM 给的是默认 9 点 / 空 / interval 模式」时才纠正
        default_crons = ("", "0 9 * * *", "0 9 * * * ", "* * * * *")
        needs_fix = (
            force
            or cur_cron in default_crons
            or cur_interval > 0
            or cur_cron.startswith("*")  # interval 模式的兜底 cron
        )
        if needs_fix:
            utc_hour = cst_hour_to_utc_hour(hour)
            parsed["cron_expr"] = f"{minute} {utc_hour} * * *"
            parsed["interval_min"] = 0
        return parsed

    # --- 3) 每周X N 点 ---
    if weekly is not None:
        dow, hour, minute = weekly
        cur_cron = str(parsed.get("cron_expr") or "").strip()
        cur_interval = int(parsed.get("interval_min") or 0)
        default_crons = ("", "0 9 * * *", "* * * * *")
        needs_fix = force or cur_cron in default_crons or cur_interval > 0
        if needs_fix:
            utc_hour = cst_hour_to_utc_hour(hour)
            parsed["cron_expr"] = f"{minute} {utc_hour} * * {_dow_to_cron(dow)}"
            parsed["interval_min"] = 0
        return parsed

    return parsed


def clean_keywords_by_rule(keywords: list, nl: str = "") -> list:
    """清洗 LLM 返回的关键词:剥掉时间/动作词,丢掉纯时间残渣。

    「每天12点给我发新能源越野车」这种 NL,LLM 可能返回
    ['每天12点', '给我发', '新能源越野车'] → 应只剩 ['新能源越野车']。
    """
    out: list[str] = []
    seen: set[str] = set()
    for kw in keywords or []:
        w = (kw or "").strip()
        if not w:
            continue
        # 含时间表达 → 整条丢掉
        if re.search(r"每(?:天|日|晚|周|隔)|[0-9０-９]{1,2}\s*[:：]?\s*点|分钟|小时", w):
            continue
        low = w.lower()
        if low in _NOISE_WORDS or low in _EN_NOISE:
            continue
        if low in seen:
            continue
        seen.add(low)
        out.append(w)
    return out
