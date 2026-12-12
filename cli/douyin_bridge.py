#!/usr/bin/env python3
"""Douyin (抖音) IM chat & shared-video frequency bridge for Murmur.

Stores local Douyin chat exports under ~/.murmur/douyin/ (100% local, never uploaded):
  - ~/.murmur/douyin/chats/*.json|*.jsonl   Imported Douyin chat logs
  - ~/.murmur/douyin/mapping.json           WeChat wxid <-> Douyin peer mapping
  - ~/.murmur/douyin/selection.json         Per-peer inclusion overrides (who enters the graph)
  - ~/.murmur/douyin/summary_cache.json     Aggregated per-peer chat + shared-video + spark stats
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import sys
import time
from collections import Counter
from datetime import datetime, date, timezone, timedelta
from pathlib import Path
from typing import Any

CST = timezone(timedelta(hours=8))
DOUYIN_DIR = Path.home() / ".murmur" / "douyin"
CHATS_DIR = DOUYIN_DIR / "chats"
MAPPING_PATH = DOUYIN_DIR / "mapping.json"
SELECTION_PATH = DOUYIN_DIR / "selection.json"
SUMMARY_CACHE_PATH = DOUYIN_DIR / "summary_cache.json"


def get_douyin_exporter_dir() -> Path:
    """Resolve optional douyin-chat-export directory portably (env -> sibling -> ~/.murmur)."""
    env_dir = (os.environ.get("MURMUR_DOUYIN_EXPORTER_DIR") or "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    sibling = Path(__file__).resolve().parents[2] / "douyin-chat-export"
    if sibling.exists():
        return sibling
    home_dir = Path.home() / ".murmur" / "douyin-chat-export"
    if home_dir.exists():
        return home_dir
    return sibling

VIDEO_MSG_TYPES = {4, 8, 77, 111, "4", "8", "77", "111", "share", "share_video", "video_share", "aweme", "video"}
VIDEO_URL_RE = re.compile(r"(v\.douyin\.com|douyin\.com/video/|iesdouyin\.com/share/video)", re.I)
SPARK_RE = re.compile(r"(火花|续火|连续聊天|spark)", re.I)
HASHTAG_RE = re.compile(r"#([^\s#@\[\]，。！？、；：\"'（）()]{1,20})")
BRACKET_TAG_RE = re.compile(r"\[[^\]]{1,16}\]")
ZH_WORD_RE = re.compile(r"[\u4e00-\u9fff]{2,4}")

CHAT_STOPWORDS = {
    "就是", "这个", "那个", "什么", "怎么", "不是", "没有", "可以", "因为", "所以",
    "但是", "如果", "然后", "觉得", "时候", "现在", "一个", "我们", "你们", "他们",
    "自己", "真的", "还是", "应该", "已经", "这样", "那样", "比较", "感觉", "有点",
    "一下", "知道", "出来", "起来", "东西", "今天", "明天", "昨天", "晚上", "早上",
    "哈哈", "哈哈哈", "哈哈哈哈", "呵呵", "好的", "可以的", "没关系", "不好意思",
    "语音", "图片", "视频", "分享", "表情", "动画", "转发", "转文字", "语音转",
}

VULN_KEYWORDS = [
    "累", "烦", "难受", "想死", "抑郁", "裸辞", "分手", "出问题", "崩溃", "哭",
    "医院", "病了", "没钱", "吵架", "失眠", "压力", "焦虑", "怕", "伤心",
    "孤独", "无助", "后悔", "心里", "说实话", "真的不行", "熬夜", "受不了",
]

VIDEO_TOPIC_RULES: list[tuple[str, list[str]]] = [
    ("搞笑/整活", ["搞笑", "抽象", "笑死", "离谱", "整活", "沙雕", "段子", "喜剧", "幽默", "反转", "梗", "鬼畜", "发疯", "哈哈", "小品"]),
    ("情感/恋爱", ["恋爱", "情侣", "暗恋", "前任", "喜欢", "心动", "男友", "女友", "对象", "表白", "长发男", "帅哥", "美女", "脱单", "情感", "暧昧", "幸福"]),
    ("游戏/二次元", ["王者", "原神", "星穹", "瓦罗兰特", "英雄联盟", "lol", "和平精英", "吃鸡", "三角洲", "游戏", "漫展", "cos", "动漫", "二次元", "天美", "马可", "手游", "steam"]),
    ("美食/探店", ["美食", "好吃", "探店", "火锅", "奶茶", "烧烤", "做饭", "零食", "甜品", "吃播", "餐厅", "外卖", "咖啡", "夜宵", "烤肉"]),
    ("萌宠/动物", ["猫", "狗", "小猫", "小狗", "哈基米", "宠物", "萌宠", "柴犬", "金毛", "布偶", "橘猫", "修狗", "修猫"]),
    ("颜值/穿搭", ["穿搭", "妆容", "化妆", "发型", "ootd", "时尚", "护肤", "显瘦", "配饰", "拍照", "氛围感", "变美", "美甲"]),
    ("校园/学习", ["大学", "校园", "室友", "老师", "考试", "期末", "考研", "作业", "宿舍", "学生", "毕业", "上课", "高数", "英语", "学习"]),
    ("音乐/影视", ["音乐", "歌", "翻唱", "演唱会", "电影", "电视剧", "综艺", "短剧", "bgm", "周杰伦", "听歌", "歌词"]),
    ("旅行/风景", ["旅行", "旅游", "露营", "海边", "风景", "日落", "打卡", "攻略", "出游", "爬山", "自驾", "城市"]),
    ("科技/数码", ["ai", "github", "代码", "电脑", "手机", "数码", "苹果", "小米", "程序", "软件", "效率", "工具", "开源", "科技"]),
    ("运动/健身", ["健身", "减肥", "跑步", "篮球", "羽毛球", "足球", "运动", "减脂", "锻炼", "体育", "瑜伽"]),
    ("生活/日常", ["日常", "vlog", "生活", "记录", "分享", "好物", "周末", "朋友", "开心", "治愈", "打工", "上班"]),
]


def _classify_video_topic(text: str) -> str:
    low = text.lower()
    for topic, kws in VIDEO_TOPIC_RULES:
        if any(kw in low for kw in kws):
            return topic
    return "其他/综合"


def ensure_dirs() -> None:
    CHATS_DIR.mkdir(parents=True, exist_ok=True)
    if not MAPPING_PATH.exists():
        MAPPING_PATH.write_text(
            json.dumps(
                {
                    "_comment": "微信 wxid -> 抖音 peer_id 或昵称",
                    "wxid_to_douyin": {},
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    if not SELECTION_PATH.exists():
        SELECTION_PATH.write_text(
            json.dumps({"overrides": {}}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def _parse_ts(raw: Any) -> int:
    if raw is None:
        return 0
    if isinstance(raw, (int, float)):
        v = int(raw)
        if v > 10_000_000_000:
            v //= 1000
        return v
    s = str(raw).strip()
    if not s:
        return 0
    if s.isdigit():
        v = int(s)
        if v > 10_000_000_000:
            v //= 1000
        return v
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return int(datetime.strptime(s[:19], fmt).replace(tzinfo=CST).timestamp())
        except ValueError:
            continue
    try:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
    except Exception:
        return 0


def _compute_streaks(day_strs: set[str]) -> tuple[int, int]:
    """Return (max_streak_days, current_streak_days) from YYYY-MM-DD strings."""
    if not day_strs:
        return 0, 0
    days = sorted(date.fromisoformat(d) for d in day_strs)
    max_streak = 1
    cur = 1
    for i in range(1, len(days)):
        if (days[i] - days[i - 1]).days == 1:
            cur += 1
            if cur > max_streak:
                max_streak = cur
        else:
            cur = 1
    today = datetime.now(CST).date()
    current_streak = cur if (today - days[-1]).days <= 1 else 0
    return max_streak, current_streak


def _is_video_share(msg: dict) -> tuple[bool, str]:
    mtype = msg.get("msg_type") or msg.get("type") or msg.get("message_type") or msg.get("aweType")
    content = msg.get("content") or msg.get("text") or ""
    aweme_id = msg.get("aweme_id") or msg.get("item_id") or ""
    title = msg.get("video_title") or msg.get("title") or msg.get("desc") or ""

    if isinstance(content, dict):
        aweme_id = aweme_id or content.get("itemId") or content.get("aweme_id") or ""
        title = title or content.get("content_title") or content.get("desc") or content.get("title") or ""
        content_str = json.dumps(content, ensure_ascii=False)
    else:
        content_str = str(content)
        if content_str.startswith("{") and ("itemId" in content_str or "aweme" in content_str or "aweType" in content_str):
            try:
                parsed = json.loads(content_str)
                aweme_id = aweme_id or parsed.get("itemId") or parsed.get("aweme_id") or ""
                title = title or parsed.get("content_title") or parsed.get("desc") or parsed.get("title") or ""
            except Exception:
                pass

    is_vid = (
        bool(aweme_id)
        or (mtype in VIDEO_MSG_TYPES)
        or bool(VIDEO_URL_RE.search(content_str))
        or ("[分享视频]" in content_str)
        or ("[视频]" in content_str and msg.get("is_share", False))
    )
    label = (str(title).strip()[:40] or (f"视频#{aweme_id}" if aweme_id else "分享视频")) if is_vid else ""
    return is_vid, label


def _is_self_msg(msg: dict) -> bool:
    if "is_self" in msg:
        return bool(msg["is_self"])
    if "isSelf" in msg:
        return bool(msg["isSelf"])
    direction = str(msg.get("direction") or msg.get("role") or "").lower()
    if direction in ("self", "me", "out", "outgoing", "sent"):
        return True
    if direction in ("other", "peer", "in", "incoming", "received"):
        return False
    return False


def _load_records_from_file(path: Path) -> list[tuple[str, str, list[dict]]]:
    out: list[tuple[str, str, list[dict]]] = []
    suffix = path.suffix.lower()

    if suffix in (".sqlite", ".db"):
        try:
            conn = sqlite3.connect(str(path))
            conn.row_factory = sqlite3.Row
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "messages" in tables:
                cols = {r[1] for r in conn.execute("PRAGMA table_info(messages)")}
                conv_col = "conversation_id" if "conversation_id" in cols else ("peer_id" if "peer_id" in cols else None)
                if conv_col:
                    grouped: dict[str, list[dict]] = {}
                    for row in conn.execute("SELECT * FROM messages"):
                        d = dict(row)
                        k = str(d.get(conv_col) or "unknown")
                        grouped.setdefault(k, []).append(d)
                    for k, msgs in grouped.items():
                        pname = str(msgs[0].get("peer_name") or msgs[0].get("nickname") or k)
                        out.append((k, pname, msgs))
            conn.close()
        except Exception:
            pass
        return out

    if suffix == ".jsonl":
        grouped_jl: dict[str, tuple[str, list[dict]]] = {}
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            pkey = str(obj.get("sec_uid") or obj.get("conversation_id") or obj.get("peer_name") or path.stem)
            pname = str(obj.get("peer_name") or obj.get("nickname") or path.stem)
            if pkey not in grouped_jl:
                grouped_jl[pkey] = (pname, [])
            grouped_jl[pkey][1].append(obj)
        for pkey, (pname, msgs) in grouped_jl.items():
            out.append((pkey, pname, msgs))
        return out

    if suffix == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            return out
        if isinstance(data, dict):
            if "conversations" in data and isinstance(data["conversations"], list):
                for conv in data["conversations"]:
                    if not isinstance(conv, dict):
                        continue
                    pkey = str(conv.get("sec_uid") or conv.get("conversation_id") or conv.get("peer_name") or conv.get("nickname") or "unknown")
                    pname = str(conv.get("peer_name") or conv.get("nickname") or pkey)
                    out.append((pkey, pname, conv.get("messages") or []))
            elif "messages" in data and isinstance(data["messages"], list):
                pkey = str(data.get("sec_uid") or data.get("conversation_id") or data.get("peer_name") or data.get("nickname") or path.stem)
                pname = str(data.get("peer_name") or data.get("nickname") or path.stem)
                out.append((pkey, pname, data["messages"]))
        elif isinstance(data, list):
            if data and isinstance(data[0], dict) and "messages" in data[0]:
                for conv in data:
                    pkey = str(conv.get("sec_uid") or conv.get("conversation_id") or conv.get("peer_name") or conv.get("nickname") or "unknown")
                    pname = str(conv.get("peer_name") or conv.get("nickname") or pkey)
                    out.append((pkey, pname, conv.get("messages") or []))
            else:
                out.append((path.stem, path.stem, [m for m in data if isinstance(m, dict)]))
    return out


def load_selection() -> dict[str, bool]:
    if not SELECTION_PATH.exists():
        return {}
    try:
        return dict(json.loads(SELECTION_PATH.read_text(encoding="utf-8")).get("overrides") or {})
    except Exception:
        return {}


def set_peer_included(peer_id: str, included: bool) -> None:
    ensure_dirs()
    ov = load_selection()
    ov[peer_id] = bool(included)
    SELECTION_PATH.write_text(json.dumps({"overrides": ov}, ensure_ascii=False, indent=2), encoding="utf-8")


def apply_selection_preset(preset: str) -> None:
    """preset: 'spark_frequent' (default), 'all', or 'none'."""
    ensure_dirs()
    cache = load_summary_cache()
    peers = cache.get("peers") or {}
    if preset == "spark_frequent":
        SELECTION_PATH.write_text(json.dumps({"overrides": {}}, ensure_ascii=False, indent=2), encoding="utf-8")
    elif preset == "all":
        SELECTION_PATH.write_text(
            json.dumps({"overrides": {k: True for k in peers}}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    elif preset == "none":
        SELECTION_PATH.write_text(
            json.dumps({"overrides": {k: False for k in peers}}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def is_peer_included(peer: dict, overrides: dict[str, bool] | None = None) -> bool:
    ov = overrides if overrides is not None else load_selection()
    pid = str(peer.get("peer_id") or "")
    if pid in ov:
        return bool(ov[pid])
    return bool(peer.get("default_included", False))


def rebuild_summary_cache() -> dict:
    ensure_dirs()
    peers: dict[str, dict[str, Any]] = {}

    for f in sorted(CHATS_DIR.glob("*")):
        if f.is_dir() or f.suffix.lower() not in (".json", ".jsonl", ".db", ".sqlite"):
            continue
        for pkey, pname, msgs in _load_records_from_file(f):
            entry = peers.setdefault(
                pkey,
                {
                    "peer_id": pkey,
                    "peer_name": pname,
                    "total_msgs": 0,
                    "self_msgs": 0,
                    "other_msgs": 0,
                    "video_shares_total": 0,
                    "video_shares_self": 0,
                    "video_shares_other": 0,
                    "spark_mentions": 0,
                    "first_ts": 0,
                    "last_ts": 0,
                    "active_days_set": set(),
                    "by_hour": Counter(),
                    "late_night_msgs": 0,
                    "init_self": 0,
                    "init_other": 0,
                    "timestamps": [],
                    "chat_words": Counter(),
                    "video_hashtags": Counter(),
                    "video_topics": Counter(),
                    "video_authors": Counter(),
                    "recent_videos": [],
                    "vuln_self": 0,
                    "vuln_other": 0,
                    "vuln_examples": [],
                    "_seen_ids": set(),
                },
            )
            # Ensure chronological order for conversation-initiation / silence stats
            msgs_sorted = sorted(
                msgs,
                key=lambda x: _parse_ts(x.get("timestamp") or x.get("create_time") or x.get("time") or x.get("created_at")),
            )
            prev_ts = 0
            for m in msgs_sorted:
                ts = _parse_ts(m.get("timestamp") or m.get("create_time") or m.get("time") or m.get("created_at"))
                raw_text = str(m.get("content") or m.get("text") or "")
                mid = str(m.get("server_message_id") or m.get("msg_id") or m.get("id") or f"{ts}:{raw_text[:24]}")
                if mid in entry["_seen_ids"]:
                    continue
                entry["_seen_ids"].add(mid)

                is_self = _is_self_msg(m)
                entry["total_msgs"] += 1
                if is_self:
                    entry["self_msgs"] += 1
                else:
                    entry["other_msgs"] += 1

                if SPARK_RE.search(raw_text):
                    entry["spark_mentions"] += 1

                if ts > 0:
                    if entry["first_ts"] == 0 or ts < entry["first_ts"]:
                        entry["first_ts"] = ts
                    if ts > entry["last_ts"]:
                        entry["last_ts"] = ts
                    dt = datetime.fromtimestamp(ts, CST)
                    entry["active_days_set"].add(dt.strftime("%Y-%m-%d"))
                    entry["by_hour"][dt.hour] += 1
                    if dt.hour >= 23 or dt.hour < 5:
                        entry["late_night_msgs"] += 1
                    if prev_ts == 0 or (ts - prev_ts) > 4 * 3600:
                        if is_self:
                            entry["init_self"] += 1
                        else:
                            entry["init_other"] += 1
                    prev_ts = ts
                    entry["timestamps"].append(ts)

                is_vid, vlabel = _is_video_share(m)
                if is_vid:
                    entry["video_shares_total"] += 1
                    if is_self:
                        entry["video_shares_self"] += 1
                    else:
                        entry["video_shares_other"] += 1
                    vtitle = str(m.get("video_title") or "").strip() or vlabel
                    vauthor = str(m.get("video_author") or "").strip()
                    vcomment = str(m.get("shared_comment") or "").strip()
                    combined_vtxt = f"{vtitle} {vcomment}".strip()
                    for tag in HASHTAG_RE.findall(combined_vtxt):
                        if len(tag) >= 2:
                            entry["video_hashtags"][tag] += 1
                    if vtitle and vtitle != "分享视频":
                        entry["video_topics"][_classify_video_topic(combined_vtxt)] += 1
                    if vauthor:
                        entry["video_authors"][vauthor] += 1
                    entry["recent_videos"].append({
                        "ts": ts,
                        "date": datetime.fromtimestamp(ts, CST).strftime("%Y-%m-%d") if ts else "",
                        "from_self": is_self,
                        "title": vtitle[:60],
                        "author": vauthor[:24],
                        "comment": vcomment[:48],
                    })
                else:
                    # Extract chat text keywords & vulnerability disclosures (skip pure bracket placeholders)
                    clean_txt = BRACKET_TAG_RE.sub(" ", raw_text).strip()
                    if clean_txt and not VIDEO_URL_RE.search(clean_txt):
                        for w in ZH_WORD_RE.findall(clean_txt):
                            if w not in CHAT_STOPWORDS and len(set(w)) > 1:
                                entry["chat_words"][w] += 1
                        if any(kw in clean_txt for kw in VULN_KEYWORDS):
                            if is_self:
                                entry["vuln_self"] += 1
                            else:
                                entry["vuln_other"] += 1
                            if len(clean_txt) >= 4 and len(entry["vuln_examples"]) < 6:
                                entry["vuln_examples"].append({
                                    "date": datetime.fromtimestamp(ts, CST).strftime("%Y-%m-%d") if ts else "",
                                    "from_self": is_self,
                                    "text": clean_txt[:120],
                                })

    now_ts = int(time.time())
    final_peers: dict[str, dict[str, Any]] = {}
    for pkey, e in peers.items():
        first_ts = e["first_ts"]
        last_ts = e["last_ts"]
        span_weeks = max(1.0, (max(last_ts, first_ts) - first_ts) / (7 * 86400)) if first_ts else 1.0
        v_total = e["video_shares_total"]
        max_streak, current_streak = _compute_streaks(e["active_days_set"])
        has_spark = (max_streak >= 3) or (e["spark_mentions"] > 0)
        is_frequent = (e["total_msgs"] >= 20) or (v_total >= 5) or (len(e["active_days_set"]) >= 5)
        default_included = has_spark or is_frequent
        douyin_score = round(e["total_msgs"] * 1.0 + v_total * 8.0 + max_streak * 5.0, 1)

        # Longest silence days
        longest_silence_days = 0
        ts_list = sorted(e["timestamps"])
        for i in range(1, len(ts_list)):
            gap_d = (ts_list[i] - ts_list[i - 1]) // 86400
            if gap_d > longest_silence_days:
                longest_silence_days = gap_d

        # Busiest hour & late night pct
        busiest_h = e["by_hour"].most_common(1)[0][0] if e["by_hour"] else 21
        busiest_hour_label = f"{busiest_h}—{(busiest_h + 2) % 24} 时"
        late_night_pct = round(e["late_night_msgs"] / max(1, e["total_msgs"]) * 100)
        self_pct = round(e["self_msgs"] / max(1, e["total_msgs"]) * 100)

        # Video topic breakdown
        v_classified_total = sum(e["video_topics"].values())
        topic_breakdown = [
            {"topic": t, "count": c, "pct": round(c / max(1, v_classified_total) * 100)}
            for t, c in e["video_topics"].most_common(6)
        ]
        top_hashtags = [{"tag": t, "count": c} for t, c in e["video_hashtags"].most_common(10)]
        top_authors = [{"author": a, "count": c} for a, c in e["video_authors"].most_common(5)]
        top_chat_words = [{"word": w, "count": c} for w, c in e["chat_words"].most_common(10)]
        recent_vids = sorted(e["recent_videos"], key=lambda x: -x["ts"])[:10]

        # Human-readable Douyin content insights
        content_notes = []
        if v_total > 0:
            if e["video_shares_self"] > e["video_shares_other"] * 1.3:
                sharer = "你更常主动分享视频给对方"
            elif e["video_shares_other"] > e["video_shares_self"] * 1.3:
                sharer = "对方更常主动分享视频给你"
            else:
                sharer = "双方互发视频很均衡"
            content_notes.append(
                f"共互发 {v_total} 个视频（你发 {e['video_shares_self']} / 对方发 {e['video_shares_other']}，{sharer}，周均 {round(v_total / span_weeks, 1)} 个）"
            )
        if topic_breakdown:
            top_t_str = "、".join(f"{x['topic']}({x['pct']}%)" for x in topic_breakdown[:3])
            content_notes.append(f"最常互发的视频类型：{top_t_str}")
        if top_hashtags:
            tag_str = " ".join(f"#{x['tag']}" for x in top_hashtags[:5])
            content_notes.append(f"高频分享视频话题：{tag_str}")
        if top_chat_words:
            w_str = "、".join(x["word"] for x in top_chat_words[:6])
            content_notes.append(f"抖音聊天高频词：{w_str}")
        if late_night_pct >= 20:
            content_notes.append(f"抖音深夜（23—5 时）互动占比 {late_night_pct}%，最活跃时段 {busiest_hour_label}")
        dy_vuln_total = e["vuln_self"] + e["vuln_other"]
        if dy_vuln_total >= 5:
            content_notes.append(f"抖音私信中扫描出 {dy_vuln_total} 次脆弱表达（你 {e['vuln_self']} 次 / 对方 {e['vuln_other']} 次）")

        final_peers[pkey] = {
            "peer_id": pkey,
            "peer_name": e["peer_name"],
            "total_msgs": e["total_msgs"],
            "self_msgs": e["self_msgs"],
            "other_msgs": e["other_msgs"],
            "self_pct": self_pct,
            "init_self": e["init_self"],
            "init_other": e["init_other"],
            "busiest_hour_label": busiest_hour_label,
            "late_night_pct": late_night_pct,
            "longest_silence_days": longest_silence_days,
            "video_shares_total": v_total,
            "video_shares_self": e["video_shares_self"],
            "video_shares_other": e["video_shares_other"],
            "videos_per_week": round(v_total / span_weeks, 2),
            "active_days": len(e["active_days_set"]),
            "max_streak_days": max_streak,
            "current_streak_days": current_streak,
            "has_spark": has_spark,
            "is_frequent": is_frequent,
            "default_included": default_included,
            "first_ts": first_ts,
            "last_ts": last_ts,
            "days_since_last": max(0, (now_ts - last_ts) // 86400) if last_ts else 9999,
            "douyin_score": douyin_score,
            "top_chat_words": top_chat_words,
            "vulnerability": {
                "self_disclose_count": e["vuln_self"],
                "other_disclose_count": e["vuln_other"],
                "total": dy_vuln_total,
                "examples": e["vuln_examples"],
            },
            "video_analysis": {
                "topic_breakdown": topic_breakdown,
                "top_hashtags": top_hashtags,
                "top_authors": top_authors,
            },
            "content_notes": content_notes,
            "recent_videos": recent_vids,
        }

    payload = {
        "updated_at": datetime.now(CST).isoformat(),
        "peer_count": len(final_peers),
        "peers": final_peers,
    }
    SUMMARY_CACHE_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def load_summary_cache() -> dict:
    if not SUMMARY_CACHE_PATH.exists():
        if CHATS_DIR.exists() and any(CHATS_DIR.iterdir()):
            return rebuild_summary_cache()
        return {"updated_at": None, "peer_count": 0, "peers": {}}
    try:
        return json.loads(SUMMARY_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"updated_at": None, "peer_count": 0, "peers": {}}


def load_mapping() -> dict[str, str]:
    if not MAPPING_PATH.exists():
        return {}
    try:
        data = json.loads(MAPPING_PATH.read_text(encoding="utf-8"))
        return dict(data.get("wxid_to_douyin") or {})
    except Exception:
        return {}


def bind_peer_to_wxid(peer_id: str, wxid: str) -> None:
    """Bind a Douyin peer_id to a WeChat wxid (or unbind if wxid is empty)."""
    ensure_dirs()
    try:
        data = json.loads(MAPPING_PATH.read_text(encoding="utf-8"))
    except Exception:
        data = {"wxid_to_douyin": {}}
    m = dict(data.get("wxid_to_douyin") or {})
    # Remove any previous wxid pointing to this peer_id
    for k in [k for k, v in m.items() if str(v) == peer_id]:
        del m[k]
    if wxid:
        m[wxid] = peer_id
    data["wxid_to_douyin"] = m
    MAPPING_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def get_douyin_signals_by_wxid(contacts_map: dict[str, str] | None = None) -> dict[str, dict[str, Any]]:
    """Return {wxid: douyin_peer_summary} for INCLUDED peers only."""
    cache = load_summary_cache()
    peers: dict[str, dict[str, Any]] = cache.get("peers") or {}
    if not peers:
        return {}

    overrides = load_selection()
    included_peers = {k: v for k, v in peers.items() if is_peer_included(v, overrides)}
    by_name = {str(v.get("peer_name") or "").strip().lower(): v for v in included_peers.values() if v.get("peer_name")}
    mapping = load_mapping()
    out: dict[str, dict[str, Any]] = {}

    for wxid, target in mapping.items():
        t_str = str(target).strip()
        if not t_str:
            continue
        if t_str in included_peers:
            out[wxid] = included_peers[t_str]
        elif t_str.lower() in by_name:
            out[wxid] = by_name[t_str.lower()]

    if contacts_map:
        for wxid, disp in contacts_map.items():
            if wxid in out or not disp:
                continue
            key = disp.strip().lower()
            if key in by_name:
                out[wxid] = by_name[key]

    return out


def get_standalone_douyin_peers(contacts_map: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Return INCLUDED Douyin peers that are NOT bound to any WeChat wxid."""
    cache = load_summary_cache()
    peers: dict[str, dict[str, Any]] = cache.get("peers") or {}
    if not peers:
        return []
    overrides = load_selection()
    bound = get_douyin_signals_by_wxid(contacts_map)
    bound_peer_ids = {str(v.get("peer_id")) for v in bound.values()}
    return [
        v for k, v in peers.items()
        if is_peer_included(v, overrides) and str(v.get("peer_id")) not in bound_peer_ids
    ]


def get_douyin_messages_for_wxid(
    wxid: str,
    *,
    display_name: str = "",
    since: int = 0,
    until: int = 0,
) -> list[Any]:
    """Return Message-like objects (create_time, sender_wxid, sender_name, text, msg_type)
    from local Douyin chats for a bound WeChat wxid, so Annual Report & Yearbook can fuse them."""
    from types import SimpleNamespace

    dy_map = get_douyin_signals_by_wxid({wxid: display_name} if display_name else None)
    dy = dy_map.get(wxid)
    if not dy:
        return []
    target_pid = str(dy.get("peer_id") or "")
    target_name = str(dy.get("peer_name") or "")
    if not target_pid:
        return []

    out: list[Any] = []
    seen: set[str] = set()
    if not CHATS_DIR.exists():
        return out
    for f in sorted(CHATS_DIR.glob("*")):
        if f.is_dir() or f.suffix.lower() not in (".json", ".jsonl", ".db", ".sqlite"):
            continue
        for pkey, pname, msgs in _load_records_from_file(f):
            if str(pkey) != target_pid and str(pname) != target_name:
                continue
            for m in msgs:
                ts = _parse_ts(m.get("timestamp") or m.get("create_time") or m.get("time") or m.get("created_at"))
                if ts <= 0:
                    continue
                if since and ts < since:
                    continue
                if until and ts >= until:
                    continue
                raw_txt = str(m.get("content") or m.get("text") or "")
                mid = str(m.get("server_message_id") or m.get("msg_id") or m.get("id") or f"{ts}:{raw_txt[:24]}")
                if mid in seen:
                    continue
                seen.add(mid)
                is_self = _is_self_msg(m)
                is_vid, vlabel = _is_video_share(m)
                txt = (f"[分享抖音视频] {m.get('video_title') or vlabel}" if is_vid else raw_txt).strip()
                out.append(SimpleNamespace(
                    create_time=ts,
                    sender_wxid=("self" if is_self else wxid),
                    sender_name=("我" if is_self else (display_name or wxid)),
                    text=txt,
                    msg_type=1,
                ))
    out.sort(key=lambda x: x.create_time)
    return out


def sync_from_chat_db(db_path: str | Path) -> dict:
    """Import conversations & messages directly from douyin-chat-export's SQLite chat.db."""
    ensure_dirs()
    p = Path(db_path)
    if not p.exists():
        return {"peer_count": 0, "msg_count": 0}
    conn = sqlite3.connect(str(p))
    conn.row_factory = sqlite3.Row
    try:
        convs = {}
        uid_freq: Counter = Counter()
        for row in conn.execute("SELECT conv_id, name, conv_type FROM conversations"):
            cid_s = str(row["conv_id"])
            convs[cid_s] = {
                "conv_id": cid_s,
                "name": str(row["name"] or cid_s),
                "conv_type": int(row["conv_type"] or 1),
            }
            parts = cid_s.split(":")
            if len(parts) >= 4 and parts[0] == "0" and parts[1] == "1":
                uid_freq[parts[2]] += 1
                uid_freq[parts[3]] += 1
        my_uid = uid_freq.most_common(1)[0][0] if uid_freq and uid_freq.most_common(1)[0][1] >= 2 else ""
        vt_map: dict[str, str] = {}
        try:
            for vt_row in conn.execute("SELECT msg_id, text_result FROM voice_transcriptions WHERE status = 'success'"):
                if vt_row["text_result"]:
                    vt_map[str(vt_row["msg_id"])] = str(vt_row["text_result"])
        except Exception:
            pass
        grouped: dict[str, list[dict]] = {}
        total_msgs = 0
        for row in conn.execute(
            "SELECT msg_id, conv_id, sender_uid, sender_name, content, msg_type, timestamp, raw_data FROM messages ORDER BY timestamp ASC"
        ):
            cid = str(row["conv_id"])
            cinfo = convs.get(cid)
            sender_uid = str(row["sender_uid"] or "")
            sender_name = str(row["sender_name"] or "")
            is_self = (bool(my_uid) and sender_uid == my_uid) or sender_uid.lower() in ("self", "me") or sender_name in ("我", "self", "me")
            raw_obj: dict[str, Any] = {}
            cj_obj: dict[str, Any] = {}
            if row["raw_data"]:
                try:
                    raw_obj = json.loads(row["raw_data"]) if isinstance(row["raw_data"], str) else {}
                except Exception:
                    raw_obj = {}
                if not my_uid and isinstance(raw_obj, dict) and "is_self" in raw_obj:
                    is_self = bool(raw_obj["is_self"])
                cj_raw = raw_obj.get("content_json") if isinstance(raw_obj, dict) else None
                if isinstance(cj_raw, str) and cj_raw.strip().startswith("{"):
                    try:
                        cj_obj = json.loads(cj_raw)
                    except Exception:
                        cj_obj = {}
                elif isinstance(cj_raw, dict):
                    cj_obj = cj_raw
            mid_str = str(row["msg_id"])
            content_txt = row["content"] or ""
            if mid_str in vt_map:
                content_txt = f"[语音转文字] {vt_map[mid_str]}"
            aweme_id = (
                cj_obj.get("itemId") or cj_obj.get("aweme_id")
                or raw_obj.get("aweme_id") or raw_obj.get("item_id") or ""
            )
            video_title = (
                cj_obj.get("content_title") or cj_obj.get("aweme_title")
                or cj_obj.get("title") or cj_obj.get("desc")
                or raw_obj.get("title") or raw_obj.get("desc") or ""
            )
            video_author = cj_obj.get("content_name") or cj_obj.get("author_name") or ""
            shared_comment = cj_obj.get("comment") or ""
            m = {
                "id": mid_str,
                "is_self": is_self,
                "timestamp": row["timestamp"],
                "msg_type": row["msg_type"],
                "content": content_txt,
                "aweme_id": str(aweme_id),
                "video_title": str(video_title),
                "video_author": str(video_author),
                "shared_comment": str(shared_comment),
            }
            grouped.setdefault(cid, []).append(m)
            total_msgs += 1
    finally:
        conn.close()

    out_convs = []
    for cid, msgs in grouped.items():
        pname = (convs.get(cid) or {}).get("name") or cid
        out_convs.append({
            "conversation_id": cid,
            "peer_name": pname,
            "messages": msgs,
        })
    auto_file = CHATS_DIR / "douyin_auto.json"
    auto_file.write_text(
        json.dumps({"conversations": out_convs}, ensure_ascii=False),
        encoding="utf-8",
    )
    summary = rebuild_summary_cache()
    return {"peer_count": summary.get("peer_count", 0), "msg_count": total_msgs}


def cmd_import(src: str) -> None:
    ensure_dirs()
    p = Path(src)
    if not p.exists():
        print(f"[错误] 路径不存在: {src}", file=sys.stderr)
        sys.exit(1)
    files = [p] if p.is_file() else [
        f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in (".json", ".jsonl", ".db", ".sqlite")
    ]
    copied = 0
    for f in files:
        dst = CHATS_DIR / f.name
        shutil.copy2(f, dst)
        copied += 1
    summary = rebuild_summary_cache()
    print(f"[OK] 已导入 {copied} 个文件，共解析 {summary['peer_count']} 位抖音好友。")


def cmd_bind(wxid: str, douyin_target: str) -> None:
    bind_peer_to_wxid(douyin_target, wxid)
    print(f"[OK] 已绑定微信 {wxid} <-> 抖音 {douyin_target}")


def cmd_stats() -> None:
    summary = rebuild_summary_cache()
    overrides = load_selection()
    peers = sorted(summary["peers"].values(), key=lambda x: -x["douyin_score"])
    if not peers:
        print(f"尚未导入抖音聊天记录。请将导出文件放入 {CHATS_DIR} 或运行: python cli/douyin_bridge.py import <路径>")
        return
    print(f"{'选入':<4} {'抖音好友':<16} {'火花':<6} {'总消息':>6} {'互发视频':>8} {'周均视频':>8} {'距今(天)':>8}")
    print("-" * 68)
    for p in peers[:30]:
        inc = "✓" if is_peer_included(p, overrides) else "·"
        spk = f"{p.get('max_streak_days',0)}天" if p.get("has_spark") else "-"
        print(
            f"{inc:<4} {p['peer_name'][:14]:<16} {spk:<6} {p['total_msgs']:>6} "
            f"{p['video_shares_total']:>8} {p['videos_per_week']:>8.2f} {p['days_since_last']:>8}"
        )


def cmd_template() -> None:
    ensure_dirs()
    sample_path = DOUYIN_DIR / "sample_format.json"
    sample = {
        "peer_name": "示例好友昵称",
        "sec_uid": "MS4wLjABAAAA_example",
        "messages": [
            {"id": "m1", "is_self": True, "timestamp": 1765100000, "msg_type": "text", "content": "续火花打卡"},
            {"id": "m2", "is_self": True, "timestamp": 1765186400, "msg_type": "share_video", "aweme_id": "7412345678901234567", "video_title": "超搞笑猫咪合集"},
            {"id": "m3", "is_self": False, "timestamp": 1765272800, "msg_type": "share_video", "aweme_id": "7412345678909999999", "video_title": "周末露营攻略"},
        ],
    }
    sample_path.write_text(json.dumps(sample, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 已生成示例模板: {sample_path}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Murmur 抖音私信 & 互发视频频率桥接器")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_imp = sub.add_parser("import", help="导入抖音聊天记录文件或目录")
    p_imp.add_argument("path")
    sub.add_parser("stats", help="查看已导入的抖音好友与互发视频统计")
    p_bind = sub.add_parser("bind", help="将微信 wxid 与抖音好友绑定")
    p_bind.add_argument("wxid")
    p_bind.add_argument("douyin_target")
    sub.add_parser("template", help="生成标准 JSON 导入模板")
    args = ap.parse_args()

    if args.cmd == "import":
        cmd_import(args.path)
    elif args.cmd == "stats":
        cmd_stats()
    elif args.cmd == "bind":
        cmd_bind(args.wxid, args.douyin_target)
    elif args.cmd == "template":
        cmd_template()


if __name__ == "__main__":
    main()
