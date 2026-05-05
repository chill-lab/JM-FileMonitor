"""
摘要器：
- 关键词：jieba.analyse.extract_tags（TF-IDF）
- 摘要句：jieba.analyse.textrank 抽关键句（基于词的 textrank，再回填到句子）
为了纯本地、零网络、零模型，采用启发式：
1. 用 textrank 取 Top-N 关键词
2. 把正文按中文标点切句
3. 给每个句子按命中关键词数 + 长度合理性打分
4. 取得分最高的若干句作为摘要
"""
from __future__ import annotations
import re
from typing import List, Tuple

import jieba
import jieba.analyse  # noqa: F401  确保 analyse 可用

# 静默 jieba 启动日志
jieba.setLogLevel(60)

_SENT_SPLIT = re.compile(r"(?<=[。！？!?；;\n])")
_WS = re.compile(r"\s+")


def _clean(text: str) -> str:
    return _WS.sub(" ", (text or "")).strip()


def split_sentences(text: str) -> List[str]:
    if not text:
        return []
    parts = _SENT_SPLIT.split(text)
    out: List[str] = []
    for p in parts:
        s = _clean(p)
        if 8 <= len(s) <= 200:
            out.append(s)
    return out


def keywords(text: str, topk: int = 12) -> List[str]:
    if not text:
        return []
    try:
        kws = jieba.analyse.extract_tags(text, topK=topk, withWeight=False)
    except Exception:
        kws = []
    return [k for k in kws if len(k) > 1]


def summarize(text: str, max_sentences: int = 5) -> Tuple[str, List[str]]:
    """
    返回 (摘要文本, 关键词列表)
    """
    text = _clean(text)
    if not text:
        return "", []

    kws = keywords(text, topk=15)
    if not kws:
        # 兜底：取前几句
        sents = split_sentences(text)
        return "  ".join(sents[:max_sentences]), []

    kw_set = set(kws)
    sents = split_sentences(text)
    if not sents:
        return text[:300], kws[:10]

    # 每句得分 = 命中关键词数 + 长度奖励 - 位置惩罚（鼓励前部）
    scored = []
    for i, s in enumerate(sents):
        hits = sum(1 for k in kw_set if k in s)
        length_score = 1.0 if 20 <= len(s) <= 120 else 0.5
        position_score = 1.0 - min(i, 50) / 100.0
        score = hits * 2 + length_score + position_score
        scored.append((score, i, s))

    scored.sort(key=lambda x: (-x[0], x[1]))
    picked = sorted(scored[:max_sentences], key=lambda x: x[1])
    summary = "  ".join(s for _, _, s in picked)
    return summary, kws[:10]


def fts_tokenize(text: str) -> str:
    """把中文文本切词后用空格连起来，便于 FTS5 检索。"""
    if not text:
        return ""
    tokens = [t for t in jieba.cut_for_search(text) if t.strip()]
    return " ".join(tokens)


# FTS5 保留字符：需要移除或转义，否则语法报错
_FTS_STRIP = re.compile(r'["\*\^\(\)\:\-]')


def build_fts_query(user_input: str) -> str:
    """
    把用户输入转成 FTS5 MATCH 语法。
    策略（精准优先，避免 OR 过度召回）：
      - 去除 FTS 保留字符
      - jieba 切词，过滤单字、过滤停用词
      - 多词：AND 连接（全部命中更精准）；同时把原始短语作为一个必选项
      - 单词/单字：直接作为查询项
    """
    if not user_input:
        return ""
    cleaned = _FTS_STRIP.sub(" ", user_input).strip()
    if not cleaned:
        return ""

    # 停用词/泛词（常见但对检索无贡献），避免召回所有文档
    stop = {
        "的", "了", "和", "与", "及", "或", "是", "在", "有", "无",
        "这", "那", "也", "都", "就", "不", "为", "以", "等",
        "关键", "关键字", "内容", "相关", "关于", "一个", "一些",
        "以及", "以下", "如何", "怎么", "什么", "哪些",
        "存在", "没有", "可以", "需要", "进行", "使用",
    }

    raw_tokens: list[str] = []
    for t in jieba.cut(cleaned):  # 精准切词，不用搜索版
        t = t.strip()
        if not t:
            continue
        if t in stop:
            continue
        is_ascii = all(ord(c) < 128 for c in t)
        if len(t) >= 2 or (is_ascii and len(t) >= 2):
            if t not in raw_tokens:
                raw_tokens.append(t)

    # 组装
    quoted = [f'"{t}"' for t in raw_tokens]

    # 原始短语（无空格）作为一个整体匹配项（允许更高的相关性加分）
    if len(cleaned) >= 2 and " " not in cleaned and cleaned not in raw_tokens:
        phrase = f'"{cleaned}"'
    else:
        phrase = ""

    if not quoted and not phrase:
        # 切不出有效词，用原始串整体匹配（兜底）
        return f'"{cleaned}"'

    if len(quoted) >= 2:
        # 多词 AND 模式
        expr = " AND ".join(quoted)
        if phrase:
            # 加上短语作为可选加权项（OR 短语，FTS5 支持括号）
            return f"({expr}) OR {phrase}"
        return expr

    # 单词：直接用
    if quoted:
        single = quoted[0]
        if phrase and phrase != single:
            return f"{single} OR {phrase}"
        return single
    return phrase
