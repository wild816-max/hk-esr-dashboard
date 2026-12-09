#!/usr/bin/env python3
"""
對 extracted_text/ 中已標記為純圖片掃描頁的頁面，
使用 Windows 內建 zh-Hant-HK OCR 引擎補齊文字並更新 .json 及 .txt 檔案。
保留原本 scanned_image_pages 標記，方便追蹤哪些檔案原屬掃描頁。
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pymupdf


CJK = r"\u4e00-\u9fff\u3400-\u4dbf\u3000-\u303f\uff00-\uffef\u2018-\u201f\u3001-\u3011"


def clean_ocr_text(raw_text: str) -> str:
    """移除 Windows 中文 OCR 在中文字元之間插入的多餘空格，保留英文詞彙空格。"""
    cleaned_lines: list[str] = []
    for line in raw_text.replace("\r\n", "\n").split("\n"):
        s = line.strip()
        # 反覆去除相鄰中文字／中文標點間的空格
        prev = None
        while prev != s:
            prev = s
            s = re.sub(rf"(?<=[{CJK}])\s+(?=[{CJK}])", "", s)
        # 去除中文與常見半形標點／數字之間不必要的空格
        s = re.sub(rf"(?<=[{CJK}])\s+(?=[0-9().,;:!?/「」『』（）])", "", s)
        s = re.sub(rf"(?<=[0-9().,;:!?/「」『』（）])\s+(?=[{CJK}])", "", s)
        cleaned_lines.append(s)
    return "\n".join(cleaned_lines).strip()


def write_updated_txt(data: dict, txt_path: Path) -> None:
    lines: list[str] = [
        f"來源檔案：{data['source_file']}",
        f"總頁數：{data['total_pages']}",
        f"提取時間：{data['extracted_at']}",
    ]

    scanned = data.get("scanned_image_pages", [])
    if scanned:
        page_list = "、".join(str(p) for p in scanned)
        lines.append(f"[提醒] 原為純圖片掃描頁（已透過 Windows zh-Hant-HK OCR 補齊文字）：第 {page_list} 頁")
    else:
        lines.append("純圖片掃描頁：無")

    blanks = data.get("blank_pages", [])
    if blanks:
        blank_list = "、".join(str(p) for p in blanks)
        lines.append(f"空白頁頁碼：第 {blank_list} 頁")

    lines.append("=" * 60)
    lines.append("")

    for page in data["pages"]:
        pnum = page["page_number"]
        lines.append(f"==================== 第 {pnum} 頁 ====================")
        if page.get("ocr_applied"):
            lines.append(f"[OCR 補齊｜原為純圖片掃描頁｜辨識字元數：{page['char_count']}]")
            lines.append(page["text"] or "[OCR 未辨識出文字]")
        elif page.get("is_scanned_image_page") and page.get("warning"):
            lines.append(f"[警告] {page['warning']}")
            if page["text"]:
                lines.append(page["text"])
        elif page.get("is_blank_page"):
            lines.append("[空白頁]")
        else:
            lines.append(page["text"])
        lines.append("")

    txt_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    root = Path(__file__).resolve().parent
    pdfs_dir = root / "pdfs"
    out_dir = root / "extracted_text"
    summary_path = out_dir / "_extraction_summary.json"
    ps_script = root / "win_ocr.ps1"

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    targets = summary.get("files_with_scanned_pages", [])
    if not targets:
        print("沒有需要 OCR 的掃描頁。")
        return 0

    tmp_dir = Path(tempfile.mkdtemp(prefix="esr_ocr_"))
    img_map: dict[str, tuple[str, int]] = {}
    img_idx = 0

    try:
        print(f"正在將 {len(targets)} 份 PDF 的掃描頁渲染為高解析度圖片（240 DPI）...")
        for item in targets:
            rel_file = item["source_file"]
            pdf_path = pdfs_dir / rel_file
            doc = pymupdf.open(pdf_path)
            try:
                for pnum in item["scanned_image_pages"]:
                    img_idx += 1
                    img_name = f"img_{img_idx:04d}.png"
                    pix = doc[pnum - 1].get_pixmap(dpi=240)
                    pix.save(str(tmp_dir / img_name))
                    img_map[img_name] = (rel_file, pnum)
            finally:
                doc.close()

        print(f"已渲染共 {img_idx} 頁圖片，開始執行 Windows zh-Hant-HK OCR...")
        ocr_json = tmp_dir / "ocr_results.json"
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(ps_script),
                "-ImageDir",
                str(tmp_dir),
                "-OutputJson",
                str(ocr_json),
                "-LangTag",
                "zh-Hant-HK",
            ],
            check=True,
            text=True,
        )

        ocr_results: dict[str, str] = json.loads(ocr_json.read_text(encoding="utf-8-sig"))

        # 按檔案分組回寫
        by_file: dict[str, dict[int, str]] = {}
        for img_name, (rel_file, pnum) in img_map.items():
            raw_ocr = ocr_results.get(img_name, "")
            by_file.setdefault(rel_file, {})[pnum] = clean_ocr_text(raw_ocr)

        total_ocr_chars = 0
        for rel_file, page_texts in by_file.items():
            stem = Path(rel_file).stem
            json_path = out_dir / f"{stem}.json"
            txt_path = out_dir / f"{stem}.txt"

            data = json.loads(json_path.read_text(encoding="utf-8"))
            data["ocr_engine"] = "Windows.Media.Ocr (zh-Hant-HK)"
            data["ocr_updated_at"] = datetime.now().isoformat(timespec="seconds")

            file_chars = 0
            for page in data["pages"]:
                pnum = page["page_number"]
                if pnum in page_texts:
                    ocr_text = page_texts[pnum]
                    non_ws = len("".join(ocr_text.split()))
                    page["ocr_applied"] = True
                    page["originally_scanned_image"] = True
                    page["text"] = ocr_text
                    page["char_count"] = non_ws
                    page["status"] = "ocr_extracted" if non_ws > 0 else "scanned_image_empty_ocr"
                    file_chars += non_ws

            total_ocr_chars += file_chars
            json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            write_updated_txt(data, txt_path)
            print(f"已更新 {stem}.txt/.json | OCR 補齊 {len(page_texts)} 頁，共 {file_chars} 字元")

        summary["ocr_completed"] = True
        summary["ocr_engine"] = "Windows.Media.Ocr (zh-Hant-HK)"
        summary["ocr_updated_at"] = datetime.now().isoformat(timespec="seconds")
        summary["total_ocr_pages"] = img_idx
        summary["total_ocr_chars"] = total_ocr_chars
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

        print(f"\nOCR 補齊完成！共處理 {img_idx} 頁，總辨識非空白字元數：{total_ocr_chars}。")
        return 0
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
