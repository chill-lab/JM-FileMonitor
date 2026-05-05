"""
基于关键词的简单分类器（无需大模型）。
匹配优先级按 CATEGORY_RULES 顺序；命中第一个即返回。
"""
from __future__ import annotations
from typing import Iterable

CATEGORY_RULES: list[tuple[str, list[str]]] = [
    # 顺序即优先级。文件名命中权重 > 内容命中。
    ("培训资料", ["培训", "学员版", "学员", "课程", "讲义", "课件", "教学", "考核", "试题"]),
    ("运营管理", ["运营管理", "经营管理", "数据分析", "绩效管理", "kpi", "运营·", "降本增效"]),
    ("制度规范", ["制度", "手册", "规范", "办法", "规定", "条例", "守则", "章程"]),
    ("财务核算", ["财务", "核算", "成本", "预算", "结算", "账务", "报销"]),
    ("医疗业务", ["门诊", "病历", "诊疗", "中医", "药品", "处方", "临床", "护理", "病区"]),
]

DEFAULT_CATEGORY = "其他"


def classify(file_name: str, text_pool: Iterable[str]) -> str:
    fname = (file_name or "").lower()
    body = " ".join(t or "" for t in text_pool).lower()

    # 第一轮：仅看文件名（更准）
    for cat, kws in CATEGORY_RULES:
        for kw in kws:
            if kw.lower() in fname:
                return cat

    # 第二轮：看正文
    for cat, kws in CATEGORY_RULES:
        for kw in kws:
            if kw.lower() in body:
                return cat
    return DEFAULT_CATEGORY
