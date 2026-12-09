#!/usr/bin/env python3
"""
從 analysis_data.json 自動計算次主題標籤與來源分類，
輸出 dashboard_data.js 供 index.html 離線（直接雙擊開啟）及本機伺服器使用。
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

# 嚴格依據 summary 內容匹配次主題標籤（避免受報告標題或檔名雜訊影響）
TAG_RULES: list[tuple[str, list[str]]] = [
    (
        "課堂表現與學與教",
        [
            "課堂", "教學", "觀課", "提問", "學與教", "課業", "專題研習", "討論",
            "滲入", "融入", "課程", "科目", "公民科", "公民與社會發展", "中史",
            "中文科", "英文科", "數學科", "科學科", "地理", "歷史科", "人文",
            "視藝", "音樂科", "生活與社會", "情境", "探究", "閱讀", "教材", "單元",
        ],
    ),
    (
        "全校規劃與統籌領導",
        [
            "全校", "規劃", "年曆", "跨科", "跨組", "協作", "統籌", "關注事項",
            "策略", "領導", "法團校董會", "委員會", "專責", "辦學理念", "校訓",
            "教師專業發展", "教師培訓", "培訓", "家校", "家長", "分工", "系統",
        ],
    ),
    (
        "全方位學習與文化體驗",
        [
            "全方位", "中華文化日", "中華文化周", "文化周", "文化日", "體驗", "展覽",
            "工作坊", "茶藝", "書法", "國畫", "中樂", "非遺", "非物質文化遺產",
            "節日", "中秋", "農曆新年", "端午", "比賽", "表演", "參觀", "聯課",
            "課外", "社團", "學會", "文物", "古蹟", "書畫", "武術", "醒獅", "中醫",
            "陶瓷", "剪紙", "戲曲", "粵劇", "園遊", "攤位",
        ],
    ),
    (
        "升旗禮與儀式教育",
        ["升國旗", "升旗", "國歌", "國旗下", "早會", "周會", "五四", "國慶", "儀式", "步操", "升旗隊"],
    ),
    (
        "內地交流與姊妹學校",
        [
            "內地", "姊妹學校", "大灣區", "考察", "交流團", "國內", "祖國",
            "北京", "上海", "廣州", "深圳", "湖南", "長沙", "寧夏", "西安",
            "福建", "四川", "杭州", "東江", "韶關", "佛山", "珠海", "南京",
        ],
    ),
    (
        "國安機制與法制教育",
        [
            "憲法", "基本法", "國安法", "維護國家安全", "國家安全條例", "安全觀",
            "總體國家安全", "機制", "指引", "監察", "圖書館", "校舍", "專業操守",
            "糧食安全", "生態安全", "網絡安全", "文化安全", "經濟安全", "資源安全",
            "科技安全", "法治", "守法", "國安教育", "國家安全教育",
        ],
    ),
    (
        "學生參與與領袖培育",
        [
            "學生領袖", "大使", "升旗隊", "義工", "參與", "分享", "匯報", "表現",
            "歸屬感", "認同", "自豪感", "自信", "主動", "積極", "情懷", "氛圍", "學生能",
        ],
    ),
    (
        "傳統美德與價值觀",
        [
            "價值觀", "美德", "孝", "仁", "禮", "誠", "品德", "德育", "關愛",
            "承擔", "堅毅", "勤勞", "同理心", "自律", "正念", "禪", "經典",
            "古詩", "文言", "成語", "歷史人物", "家國情懷", "傳統文化", "中華文化",
        ],
    ),
    (
        "自評回饋與成效檢視",
        ["自評", "評估", "數據", "檢討", "回饋", "問卷", "成效", "檢視", "跟進", "準則", "反思"],
    ),
    (
        "STEAM與創科國情",
        ["STEAM", "STREAM", "科技", "創科", "航天", "人工智能", "AI", "走馬燈", "中醫藥", "創新", "科學", "生態", "保育", "沙漠", "基建"],
    ),
]


def parse_evidence(evidence: str) -> dict[str, str]:
    parts = [p.strip() for p in evidence.split("｜")]
    source_file = parts[1] if len(parts) >= 2 else ""
    page_ref = parts[2] if len(parts) >= 3 else ""
    quote = "｜".join(parts[3:]) if len(parts) >= 4 else evidence
    return {
        "source_file": source_file,
        "page_ref": page_ref,
        "quote": quote,
    }


def classify_tags(summary: str, domain: str) -> list[str]:
    matched: list[str] = []
    for tag, keywords in TAG_RULES:
        if any(kw in summary for kw in keywords):
            matched.append(tag)
    if not matched:
        # 保底依範疇歸類
        if domain == "國家安全教育":
            matched.append("國安機制與法制教育")
        elif domain == "中華文化":
            matched.append("傳統美德與價值觀")
        else:
            matched.append("全校規劃與統籌領導")
    return matched


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    root = Path(__file__).resolve().parent
    data_path = root / "analysis_data.json"
    records: list[dict[str, Any]] = json.loads(data_path.read_text(encoding="utf-8"))

    enriched: list[dict[str, Any]] = []
    tag_counter: Counter[str] = Counter()
    cat_counter: Counter[str] = Counter()

    for rec in records:
        ev_info = parse_evidence(rec["evidence"])
        is_iar = rec["school"].startswith("教育局視學周年報告")
        source_category = "教育局視學周年報告" if is_iar else "個別中學外評報告"
        cat_counter[source_category] += 1

        tags = classify_tags(rec["summary"], rec["domain"])
        for t in tags:
            tag_counter[t] += 1

        enriched.append(
            {
                **rec,
                "source_category": source_category,
                "source_file": ev_info["source_file"],
                "page_ref": ev_info["page_ref"],
                "quote": ev_info["quote"],
                "tags": tags,
            }
        )

    payload = {
        "total_records": len(enriched),
        "tag_order": [t for t, _ in TAG_RULES],
        "records": enriched,
    }

    js_content = (
        "// 自動由 build_dashboard.py 根據 analysis_data.json 產生，請勿手動修改\n"
        f"window.ESR_DASHBOARD_DATA = {json.dumps(payload, ensure_ascii=False, indent=2)};\n"
    )
    out_js = root / "dashboard_data.js"
    out_js.write_text(js_content, encoding="utf-8")

    print(f"已產生 {out_js.name}（共 {len(enriched)} 筆紀錄）")
    print(f"來源分類：{dict(cat_counter)}")
    print("次主題標籤分佈：")
    for tag, _ in TAG_RULES:
        print(f"  - {tag}：{tag_counter[tag]} 筆")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
