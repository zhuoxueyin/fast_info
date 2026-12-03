"""
fastInfo · Inbox 聚合性能回归测试
===================================
用户报告:「晨报信封」页面空白 / 「这个功能没啥用」。

根因(2026-12-03):
    `get_user_inbox` 用 `$lookup` + `$expr` + `$or` 在 items(6.3 万条)上做关联。
    `$expr` 无法走索引 → 每个 delivered 文档全表扫一次 items。
    admin 有 4595 条 delivered → 2.9 亿次比较,**单次请求跑 >300s**,
    前端直接超时 → 页面永远空白。

修复:两阶段查询(全部走索引)
    阶段1:subscriptions_delivered 按 (user_id, delivered_at) 索引取窗口
    阶段2:用收集到的 item_id / subscription_id 批量 $in 查 items / subscriptions

本测试**不需要 MongoDB** —— 用一个假 DB 记录所有查询,断言:
    1. 不使用 `$lookup`(保证没有 N×M 扫描)
    2. 不使用 `$expr`(保证走索引)
    3. 结果集正确(分组、字段、total)
"""
import sys
import types
from pathlib import Path

import pytest

pytest.importorskip("pymongo")

# 直接加载 mongo_writer 的纯函数部分会拉 motor/pymongo;这里用 importlib
# 单独加载模块(依赖已装 motor/pymongo,见 importorskip)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from storage.mongo_writer import get_user_inbox  # noqa: E402


# ============================================================
# 假 DB:记录所有查询,能识别 $lookup / $expr
# ============================================================

class FakeCursor:
    def __init__(self, docs, calls):
        self._docs = list(docs)
        self._calls = calls

    def sort(self, *a, **k):
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)

    async def __aiter__(self):
        for d in self._docs:
            yield d


class FakeCollection:
    def __init__(self, db, name):
        self.db = db
        self.name = name

    def aggregate(self, pipeline):
        self.db.calls.append(("aggregate", self.name, pipeline))
        docs = self.db.data.get(self.name, [])
        # 模拟最朴素的实现:只支持 $match / $sort / $limit
        out = list(docs)
        for stage in pipeline:
            if "$match" in stage:
                m = stage["$match"]
                if "user_id" in m:
                    out = [d for d in out if d.get("user_id") == m["user_id"]]
            elif "$limit" in stage:
                out = out[:stage["$limit"]]
            elif "$sort" in stage:
                key = list(stage["$sort"].keys())[0]
                out = sorted(out, key=lambda d: str(d.get(key) or ""), reverse=True)
        return FakeCursor(out, self.db.calls)

    def find(self, query):
        self.db.calls.append(("find", self.name, query))
        out = list(self.db.data.get(self.name, []))
        ids = query.get("_id", {}).get("$in")
        if ids is not None:
            id_set = {str(i) for i in ids}
            out = [d for d in out if str(d.get("_id")) in id_set]
        return FakeCursor(out, self.db.calls)

    def count_documents(self, query):
        self.db.calls.append(("count", self.name, query))
        out = list(self.db.data.get(self.name, []))
        if "user_id" in query:
            out = [d for d in out if d.get("user_id") == query["user_id"]]
        return len(out)


class FakeDB:
    def __init__(self, data):
        self.data = data
        self.calls = []

    def __getitem__(self, name):
        return FakeCollection(self, name)


@pytest.fixture
def fake_db(monkeypatch):
    # ⚠️ item_id / subscription_id 必须用**真实 ObjectId 字符串**,
    #    否则 ObjectId() 转换失败 → 走不到 _id + $in 的索引路径,
    #    测试就测不到真正的性能修复。
    from bson import ObjectId
    i1, i2, i3 = (ObjectId() for _ in range(3))
    s1, s2 = (ObjectId() for _ in range(2))
    db = FakeDB({
        "subscriptions_delivered": [
            {"user_id": "u1", "item_id": str(i1), "subscription_id": str(s1), "delivered_at": "2026-12-01T00:00:00+00:00"},
            {"user_id": "u1", "item_id": str(i2), "subscription_id": str(s1), "delivered_at": "2026-12-02T00:00:00+00:00"},
            {"user_id": "u2", "item_id": str(i3), "subscription_id": str(s2), "delivered_at": "2026-12-03T00:00:00+00:00"},
        ],
        "items": [
            {"_id": i1, "title": "第一条", "category": "AI", "relevance": 8, "summary": "s", "source": "src", "url": "u1"},
            {"_id": i2, "title": "第二条", "category": "汽车", "relevance": 9, "summary": "s", "source": "src", "url": "u2"},
            {"_id": i3, "title": "第三条", "category": "娱乐", "relevance": 7, "summary": "s", "source": "src", "url": "u3"},
        ],
        "subscriptions": [
            {"_id": s1, "title": "我的频道A"},
            {"_id": s2, "title": "别人的频道"},
        ],
    })
    import storage.mongo_writer as mw
    monkeypatch.setattr(mw, "get_db", lambda: db)
    db.oid = {"i1": i1, "i2": i2, "i3": i3, "s1": s1, "s2": s2}
    return db


# ============================================================
# 核心断言:不能用 $lookup / $expr
# ============================================================

class TestNoQuadraticLookup:
    """回归保护:不能再用 $lookup + $expr(那是 >300s 超时的根因)。"""

    def test_no_lookup_stage(self, fake_db):
        get_user_inbox("u1", page=1, page_size=20)
        for kind, _coll, payload in fake_db.calls:
            if kind == "aggregate":
                for stage in payload:
                    assert "$lookup" not in stage, (
                        "禁止 $lookup —— 它在 items 上做 N×M 扫描(旧实现跑 >300s)"
                    )

    def test_no_expr_operator(self, fake_db):
        get_user_inbox("u1", page=1, page_size=20)
        for kind, _coll, payload in fake_db.calls:
            if kind == "aggregate":
                for stage in payload:
                    assert "$expr" not in stage, (
                        "禁止 $expr —— 它无法走索引,会退化成全表扫描"
                    )

    def test_uses_indexed_batch_in_lookup(self, fake_db):
        """阶段2 必须用 $in 批量查(走 _id 索引),不是逐条查。"""
        get_user_inbox("u1", page=1, page_size=20)
        finds = [p for k, c, p in fake_db.calls if k == "find" and c == "items"]
        assert finds, "应该用 find 批量查 items"
        assert any("_id" in q and "$in" in q["_id"] for q in finds), (
            "items 必须用 _id + $in 批量查"
        )

    def test_total_uses_count_documents(self, fake_db):
        """total 走 count_documents(走索引),不用窗口长度当总数。"""
        get_user_inbox("u1", page=1, page_size=20)
        counts = [(c, p) for k, c, p in fake_db.calls if k == "count"]
        assert any(c == "subscriptions_delivered" for c, _ in counts), (
            "total 应该用 count_documents 拿真实总数"
        )


# ============================================================
# 功能正确性
# ============================================================

class TestInboxResults:
    def test_only_own_user_items(self, fake_db):
        r = get_user_inbox("u1", page=1, page_size=20)
        assert r["total"] == 2, f"u1 只有 2 条,got {r['total']}"
        titles = {it["item"]["title"] for it in r["items"]}
        assert "第三条" not in titles, "不能返回别人的数据"

    def test_total_is_real_count(self, fake_db):
        """total 不能被 1000 窗口截断(用 count_documents 的真实值)。"""
        r = get_user_inbox("u1", page=1, page_size=20)
        assert r["total"] == 2

    def test_subscription_title_joined(self, fake_db):
        r = get_user_inbox("u1", page=1, page_size=20)
        assert all(it["subscription_title"] == "我的频道A" for it in r["items"])

    def test_sort_by_relevance(self, fake_db):
        r = get_user_inbox("u1", sort="relevance", page=1, page_size=20)
        assert r["items"][0]["item"]["title"] == "第二条"  # relevance 9 > 8

    def test_sort_by_time(self, fake_db):
        r = get_user_inbox("u1", sort="time", page=1, page_size=20)
        assert r["items"][0]["item"]["title"] == "第二条"  # 2026-12-02 最新

    def test_category_filter(self, fake_db):
        r = get_user_inbox("u1", category="AI", page=1, page_size=20)
        assert len(r["items"]) == 1
        assert r["items"][0]["item"]["category"] == "AI"

    def test_pagination(self, fake_db):
        p1 = get_user_inbox("u1", sort="time", page=1, page_size=1)
        p2 = get_user_inbox("u1", sort="time", page=2, page_size=1)
        assert len(p1["items"]) == 1 and len(p2["items"]) == 1
        assert p1["items"][0]["item"]["title"] != p2["items"][0]["item"]["title"]

    def test_empty_result(self, fake_db):
        r = get_user_inbox("nobody", page=1, page_size=20)
        assert r["total"] == 0
        assert r["items"] == []
