#!/usr/bin/env python3
"""
整合 batch_01.json、batch_02.json、batch_03.json 為 analysis_data.json，
為每筆資料加上唯一 id（rec_0001 起），並進行：
1. 欄位齊全與值域驗證（school, domain, type, summary, evidence）
2. 繁體中文統一性檢查（簡體字偵測 + Big5-HKSCS 異常字元掃描）
3. 重複紀錄檢查
4. 24 份報告／學校總紀錄數及各範疇／類型交叉統計
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

BATCH_FILES = ["batch_01.json", "batch_02.json", "batch_03.json"]
OUTPUT_FILE = "analysis_data.json"

REQUIRED_FIELDS = ("school", "domain", "type", "summary", "evidence")
VALID_DOMAINS = ("國民教育", "國家安全教育", "中華文化")
VALID_TYPES = ("評核要求", "做得好", "做得不夠好")

# 常見純簡體字（絕非標準繁體字）檢查表
SIMPLIFIED_ONLY_CHARS = set(
    "国学体发实历华语经统评习师关强设进运优达标规导观义爱党宪区湾传艺节礼仪读"
    "写讲听谈访览参队织构办务资讯网术创举绩总结议复审检监护卫齐丰广显跃换转连"
    "系属认归怀热诚谨严细专业员长问书画乐剧戏馆园场际亚欧陆边疆防稳乱肃贪腐"
    "泽润弘扬承继伟丽壮阔灿烂辉煌腾飞跃迁焕兴盛荣繁荣誉骄傲谦逊诚挚笃慎勤奋励"
    "志坚韧毅恒远博渊邃精粹蕴涵养陶冶熏陶浸润潜移默化贯彻执行落实推进深化拓展"
    "优化完善强化巩固提升增强促进激发培养培育引导启发鼓励支持协助配合联动协同整"
    "合统筹规划策划设计编排组织开展举办举行参与体验实践探索探究研讨交流分享展示"
    "汇报反馈检讨评估评价监测督导问责改进改善修正补足弥补克服解决应对挑战困难障"
    "碍隐患风险危机安全保障维护捍卫遵守遵循贯彻坚持秉持践行体现彰显展现反映呈现"
    "凸显突出显著明显持续稳定长期长远全面系统深入广泛多元丰富生动活泼扎实有效切"
    "实务实严谨规范标准科学合理适当适切恰当精准针对重点核心关键基础根本首要优先"
    "个为与东两严丧丰临举么义乐习书买乱争于亏云亚产亲亵亿仅从仑仓仪们价众优伙"
    "会伞伟传伤伦伪伫体余佣佥侠侣侥侦侧侨侪侬侮侯侵便促俄俊俏俐俗俘保俞俟信俩"
    "俭修俯俱俸俺俾倍倒倔倘候倚借倡倦倩倪债值倾假伟偏做停健偶偷偿傀傅傍储催傲"
    "傻像僚僧僵僻儿兑党兰关兴兹养兽内冈册写军农冢冯冲决况冻净凄准凉凌减凑凛几"
    "凤凭凯击凿刍划刘则刚创删别刮制刷券刹刺刻剂剐剑剥剧剩剪副割劝办务动励劲劳"
    "势勋匀包匆汇匮区医华协单卖卢卤卧卫却卷厂厅历厉压厌厕厘厚原厢厦厨厮去县参"
    "双发变叙叠叶号叹叽吁吃合吊同后向吓吕吗君吝吞吟吠否吧吨吩含听启吴呐吸吹吻"
    "吼呀呆呈告员呜呢周味呵呼命和咏咐咒咕咖咙咨咪咬咯咱咳咸咽哀品哄哆哇哈响哎"
    "哑哗哟哥哨哩哭哲哺哼唆唇唉唐唤唧售唯唱唾啃啄商啊问启哑啸啼喀喂善喇喉喊喋"
    "喏喔喘喜喝喧喳喷喻嗒嗅呛啬吗嗜嗟嗡嗣嗤嗦嗨嗯嘀嘉尝嘘嘛嘱嘲嘴嘶嘹嘻嘿器噩"
    "噪噬喷嚏嚣严嚷嚼囊四回因团园困囱围固国图圆圈土圣在地场坂均坊坎坏坐坑块坚"
    "坛坝坞坟坠坡坤坦坪坯坷垂垃垄型垒垛垢垦垫垮埃埋城域埠培基堂堆堕堡堤堪堰堵"
    "塌塑塔涂塘塞填尘境墓墙增墨墩壁坛压坏垄垒垦垫坠堕墙"
)
# 移除實際上同時也是標準繁體字的字符（避免誤報）
VALID_TRAD_INTERSECTION = set(
    "史文民生中大上下左右前後新舊老少男女高低大小長短好壞是非有無多寡"
    "核統評關強進達標導觀愛憲港澳門傳藝節禮儀讀寫講聽談訪覽參隊組構制"
    "資網術創績總議複審檢監護衛齊備豐廣顯著躍升換轉連繫屬認歸懷熱誠謹"
    "嚴細專業員長問書畫樂劇戲館園場際亞歐陸邊疆防穩亂肅貪腐澤潤弘揚承"
    "繼偉麗壯闊燦爛輝煌騰飛躍遷煥興盛榮繁榮譽驕傲謙遜誠摯篤慎勤奮勵志"
    "堅韌毅恆遠博淵邃精粹蘊涵養陶冶熏陶浸潤潛移默化貫徹執行落實推進深化"
    "拓展優化完善強化鞏固提升增強促進激發培養培育引導啟發鼓勵支持協助配合"
    "聯動協同整合統籌規劃策劃設計編排組織開展舉辦舉行參與體驗實踐探索探究"
    "研討交流分享展示匯報反饋檢討評估評價監測督導問責改進改善修正補足彌補"
    "克服解決應對挑戰困難障礙隱患風險危機安全保障維護捍衛遵守遵循貫徹堅持"
    "秉持踐行體現彰顯展現反映呈現凸顯突出顯著明顯持續穩定長期長遠全面系統"
    "深入廣泛多元豐富生動活潑扎實有效切實務實嚴謹規範標準科學合理適當適切"
    "恰當精準針對重點核心關鍵基礎根本首要優先"
    "于云交亮人今介他付代令以仰仲任仿企伊伍伏伐休伯伴伸似但位低住佐佑何"
    "余佛作佩佳使例侍供依侵便促俄俊俏俐俗俘保俞俟信修俯俱俸俺俾倍倒倔倘"
    "候倚借倡倦倩倪值傾假偏做停健偶偷傀傅傍催傲傻像僚僧僵僻克免兔入全八"
    "公六共兵具典兼冒冠冬冰冷冶准涼凌減湊凜凡凱出函刀分切刊刑列初判利別"
    "刮制刷券刹刺刻劑剝剩剪副割力功加助努劫勁勇勉勒動務勝勞勢勤勺勿包匆"
    "化北匠匡匪匹區十千升午半卑卒協南博卜占卡印危即卷卸卿厄厚原去參又友"
    "反叔取受口古句另只叫召叮可台叱史右司吃合吊同名字吐向君吝吞吟吠否吧"
    "吩含吳吸吹吻吼呀呆呈告呢周味呵呼命和詠咐咒咕咖咨咬咯咱咳咸咽哀品哄"
    "哆哇哈哎哨哩哭哲哺哼唆唇唉唐喚售唯唱唾啃啄商啊啼喀喂善喇喉喊喋喏喔"
    "喘喜喝喧喳噴喻嗅嗜嗟嗡嗣嗤嗦嗨嗯嘀嘉嘗噓嘛囑嘲嘴嘶嘹嘻嘿器噩噪噬嚏"
    "嚷嚼囊四回因困固圈土在圭地坂均坊坎坐坑坡坤坦坪坯坷垂型垛垢埃埋城域"
    "埠培基堂堆堡堤堪堰堵塌塑塔塗塘塞填境墓增墨墩壁"
)
STRICT_SIMPLIFIED = SIMPLIFIED_ONLY_CHARS - VALID_TRAD_INTERSECTION


def find_simplified_or_non_hkscs(text: str) -> tuple[list[str], list[str]]:
    """回傳 (命中的純簡體字清單, 無法以 Big5-HKSCS 編碼的漢字清單)。"""
    simp_found: list[str] = []
    non_hkscs_found: list[str] = []
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff":
            if ch in STRICT_SIMPLIFIED:
                simp_found.append(ch)
            try:
                ch.encode("big5hkscs")
            except UnicodeEncodeError:
                non_hkscs_found.append(ch)
    return sorted(set(simp_found)), sorted(set(non_hkscs_found))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    root = Path(__file__).resolve().parent
    merged: list[dict[str, Any]] = []
    errors: list[str] = []
    simp_warnings: list[str] = []
    hkscs_warnings: list[str] = []
    seen_keys: set[tuple[str, str, str, str]] = set()
    duplicate_count = 0

    batch_counts: dict[str, int] = {}

    for batch_name in BATCH_FILES:
        batch_path = root / batch_name
        if not batch_path.exists():
            print(f"錯誤：找不到 {batch_name}", file=sys.stderr)
            return 1

        raw = json.loads(batch_path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            print(f"錯誤：{batch_name} 不是 JSON 陣列。", file=sys.stderr)
            return 1

        batch_counts[batch_name] = len(raw)

        for idx, item in enumerate(raw, start=1):
            if not isinstance(item, dict):
                errors.append(f"{batch_name} 第 {idx} 筆不是 JSON 物件")
                continue

            missing = [f for f in REQUIRED_FIELDS if f not in item or not isinstance(item[f], str) or not item[f].strip()]
            extra = [k for k in item.keys() if k not in REQUIRED_FIELDS]
            if missing:
                errors.append(f"{batch_name} 第 {idx} 筆缺少或空白欄位：{missing}")
                continue
            if extra:
                errors.append(f"{batch_name} 第 {idx} 筆含未預期欄位：{extra}")

            school = item["school"].strip()
            domain = item["domain"].strip()
            rec_type = item["type"].strip()
            summary = item["summary"].strip()
            evidence = item["evidence"].strip()

            if domain not in VALID_DOMAINS:
                errors.append(f"{batch_name} 第 {idx} 筆 domain 非法值：{domain!r}")
            if rec_type not in VALID_TYPES:
                errors.append(f"{batch_name} 第 {idx} 筆 type 非法值：{rec_type!r}")

            dup_key = (school, domain, rec_type, summary)
            if dup_key in seen_keys:
                duplicate_count += 1
            seen_keys.add(dup_key)

            rec_id = f"rec_{len(merged) + 1:04d}"

            for field_name, val in (
                ("school", school),
                ("domain", domain),
                ("type", rec_type),
                ("summary", summary),
                ("evidence", evidence),
            ):
                simp, non_hkscs = find_simplified_or_non_hkscs(val)
                if simp:
                    simp_warnings.append(f"{rec_id} ({batch_name} #{idx} {field_name}): 簡體字 {simp}")
                if non_hkscs:
                    hkscs_warnings.append(f"{rec_id} ({batch_name} #{idx} {field_name}): 非 Big5-HKSCS 漢字 {non_hkscs}")

            merged.append(
                {
                    "id": rec_id,
                    "school": school,
                    "domain": domain,
                    "type": rec_type,
                    "summary": summary,
                    "evidence": evidence,
                }
            )

    out_path = root / OUTPUT_FILE
    out_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")

    # 統計
    domain_counter = Counter(r["domain"] for r in merged)
    type_counter = Counter(r["type"] for r in merged)
    cross_counter = Counter((r["domain"], r["type"]) for r in merged)

    school_order: list[str] = []
    school_stats: dict[str, dict[str, Counter]] = defaultdict(lambda: {"domain": Counter(), "type": Counter()})
    for r in merged:
        s = r["school"]
        if s not in school_stats:
            school_order.append(s)
        school_stats[s]["domain"][r["domain"]] += 1
        school_stats[s]["type"][r["type"]] += 1

    print("=" * 72)
    print("合併與驗證報告 (analysis_data.json)")
    print("=" * 72)
    print(f"各批次筆數：{batch_counts}")
    print(f"合併總筆數：{len(merged)} 筆（ID 範圍：{merged[0]['id']} ～ {merged[-1]['id']}）")
    print(f"涵蓋學校／報告數：{len(school_order)} 份")
    print(f"欄位／值域錯誤數：{len(errors)}")
    print(f"完全重複紀錄數：{duplicate_count}")
    print(f"純簡體字檢出數：{len(simp_warnings)}")
    print(f"非 Big5-HKSCS 漢字檢出數：{len(hkscs_warnings)}")

    if errors:
        print("\n[錯誤明細]")
        for e in errors:
            print("  -", e)
    if simp_warnings:
        print("\n[簡體字明細]")
        for w in simp_warnings:
            print("  -", w)
    if hkscs_warnings:
        print("\n[非 Big5-HKSCS 漢字明細]")
        for w in hkscs_warnings:
            print("  -", w)

    print("\n--- 各範疇分佈 ---")
    for d in VALID_DOMAINS:
        c = domain_counter[d]
        pct = c / len(merged) * 100 if merged else 0
        print(f"  {d}：{c} 筆（{pct:.1f}%）")

    print("\n--- 各類型分佈 ---")
    for t in VALID_TYPES:
        c = type_counter[t]
        pct = c / len(merged) * 100 if merged else 0
        print(f"  {t}：{c} 筆（{pct:.1f}%）")

    print("\n--- 範疇 × 類型交叉表 ---")
    for d in VALID_DOMAINS:
        row = " | ".join(f"{t}: {cross_counter[(d, t)]}" for t in VALID_TYPES)
        print(f"  {d} -> {row} | 小計: {domain_counter[d]}")

    print("\n--- 24 份學校／報告逐一統計 ---")
    for idx, s in enumerate(school_order, start=1):
        d_cnt = school_stats[s]["domain"]
        t_cnt = school_stats[s]["type"]
        tot = sum(d_cnt.values())
        print(
            f"  {idx:02d}. {s} | 總計 {tot:2d} 筆 | "
            f"國民:{d_cnt['國民教育']:2d} 國安:{d_cnt['國家安全教育']:2d} 中華文化:{d_cnt['中華文化']:2d} | "
            f"要求:{t_cnt['評核要求']:2d} 亮點:{t_cnt['做得好']:2d} 建議:{t_cnt['做得不夠好']:2d}"
        )

    return 0 if not errors and not simp_warnings else 2


if __name__ == "__main__":
    raise SystemExit(main())
