#!/usr/bin/env python3
"""
PDF 批次文字提取工具（支援按頁提取與純圖片掃描頁偵測）

功能：
1. 讀取 pdfs/ 資料夾內所有 .pdf 檔案。
2. 逐頁提取文字內容，保留原文頁碼以便後續分析及證據溯源。
3. 自動偵測「純圖片掃描頁」（可提取文字極少或為空且頁內含圖片），
   並在輸出檔及執行摘要中標記頁碼提醒使用者。
4. 同步輸出 .json（結構化資料）與 .txt（純文字閱讀版）至 extracted_text/ 資料夾，
   另產生彙整報告 _extraction_summary.json 與 _scanned_pages_report.txt。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import pymupdf
except ImportError:
    print(
        "錯誤：尚未安裝 PyMuPDF 套件。請先執行：pip install -r requirements.txt",
        file=sys.stderr,
    )
    sys.exit(1)


def configure_console_encoding() -> None:
    """確保 Windows 終端機正確輸出繁體中文。"""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def clean_page_text(raw_text: str) -> str:
    """清理每行尾端多餘空白並統一換行符號，保留原有段落與閱讀結構。"""
    lines = [line.rstrip() for line in raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return "\n".join(lines).strip()


def calculate_image_coverage(page: pymupdf.Page) -> float:
    """計算頁面內圖片覆蓋面積佔整頁面積的比例（上限為 1.0）。"""
    page_area = abs(page.rect.width * page.rect.height)
    if page_area <= 0:
        return 0.0

    total_img_area = 0.0
    try:
        for img_info in page.get_image_info(xrefs=True):
            bbox = img_info.get("bbox")
            if not bbox:
                continue
            rect = pymupdf.Rect(bbox) & page.rect
            if rect.is_empty or rect.is_infinite:
                continue
            total_img_area += abs(rect.width * rect.height)
    except Exception:
        return 0.0

    return min(1.0, total_img_area / page_area)


def extract_single_pdf(pdf_path: Path, min_chars: int = 20) -> dict[str, Any]:
    """讀取單一 PDF 並按頁提取文字及掃描頁偵測資訊。"""
    doc = pymupdf.open(pdf_path)
    pages_data: list[dict[str, Any]] = []
    scanned_image_pages: list[int] = []
    blank_pages: list[int] = []
    vector_only_pages: list[int] = []

    try:
        total_pages = len(doc)
        for idx in range(total_pages):
            page_num = idx + 1
            page = doc[idx]

            raw_text = page.get_text("text") or ""
            cleaned_text = clean_page_text(raw_text)
            non_ws_chars = len("".join(cleaned_text.split()))

            images = page.get_images(full=True)
            image_count = len(images)
            image_coverage = round(calculate_image_coverage(page), 3) if image_count > 0 else 0.0

            is_scanned_image_page = False
            is_blank_page = False
            status = "text"
            warning: str | None = None

            if non_ws_chars < min_chars:
                if image_count > 0:
                    is_scanned_image_page = True
                    status = "scanned_image"
                    scanned_image_pages.append(page_num)
                    warning = (
                        f"第 {page_num} 頁疑為純圖片掃描頁"
                        f"（可提取文字僅 {non_ws_chars} 字元，偵測到 {image_count} 張圖片，"
                        f"圖片覆蓋率約 {int(image_coverage * 100)}%），建議另行使用 OCR 處理。"
                    )
                else:
                    drawings_count = len(page.get_drawings())
                    if non_ws_chars == 0 and drawings_count == 0:
                        is_blank_page = True
                        status = "blank"
                        blank_pages.append(page_num)
                    elif non_ws_chars == 0 and drawings_count > 0:
                        is_scanned_image_page = True
                        status = "vector_graphic_only"
                        vector_only_pages.append(page_num)
                        scanned_image_pages.append(page_num)
                        warning = (
                            f"第 {page_num} 頁無可提取文字，但含 {drawings_count} 個向量圖形物件"
                            "（文字可能已轉為外框路徑或純圖表），建議人工查核或 OCR 處理。"
                        )
                    else:
                        status = "short_text"

            pages_data.append(
                {
                    "page_number": page_num,
                    "char_count": non_ws_chars,
                    "image_count": image_count,
                    "image_coverage": image_coverage,
                    "is_scanned_image_page": is_scanned_image_page,
                    "is_blank_page": is_blank_page,
                    "status": status,
                    "warning": warning,
                    "text": cleaned_text,
                }
            )
    finally:
        doc.close()

    return {
        "source_file": pdf_path.name,
        "total_pages": len(pages_data),
        "extracted_at": datetime.now().isoformat(timespec="seconds"),
        "min_chars_threshold": min_chars,
        "scanned_image_pages": scanned_image_pages,
        "vector_only_pages": vector_only_pages,
        "blank_pages": blank_pages,
        "has_scanned_image_pages": len(scanned_image_pages) > 0,
        "pages": pages_data,
    }


def write_txt_output(result: dict[str, Any], txt_path: Path) -> None:
    """輸出按頁標記頁碼及掃描頁提醒的 .txt 檔案。"""
    lines: list[str] = [
        f"來源檔案：{result['source_file']}",
        f"總頁數：{result['total_pages']}",
        f"提取時間：{result['extracted_at']}",
    ]

    if result["scanned_image_pages"]:
        page_list = "、".join(str(p) for p in result["scanned_image_pages"])
        lines.append(f"[提醒] 純圖片掃描頁／無文字圖形頁頁碼：第 {page_list} 頁")
    else:
        lines.append("純圖片掃描頁：無")

    if result["blank_pages"]:
        blank_list = "、".join(str(p) for p in result["blank_pages"])
        lines.append(f"空白頁頁碼：第 {blank_list} 頁")

    lines.append("=" * 60)
    lines.append("")

    for page in result["pages"]:
        pnum = page["page_number"]
        lines.append(f"==================== 第 {pnum} 頁 ====================")
        if page["is_scanned_image_page"] and page["warning"]:
            lines.append(f"[警告] {page['warning']}")
            if page["text"]:
                lines.append("--- 頁面僅存文字 ---")
                lines.append(page["text"])
        elif page["is_blank_page"]:
            lines.append("[空白頁]")
        else:
            lines.append(page["text"])
        lines.append("")

    txt_path.write_text("\n".join(lines), encoding="utf-8")


def write_json_output(result: dict[str, Any], json_path: Path) -> None:
    """輸出結構化按頁提取的 .json 檔案。"""
    json_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def format_page_ranges(pages: list[int]) -> str:
    """將頁碼清單整理為易讀格式，例如 [1, 2, 3, 5] -> '1-3, 5'。"""
    if not pages:
        return "無"
    sorted_pages = sorted(set(pages))
    ranges: list[str] = []
    start = prev = sorted_pages[0]
    for p in sorted_pages[1:]:
        if p == prev + 1:
            prev = p
        else:
            ranges.append(f"{start}-{prev}" if start != prev else str(start))
            start = prev = p
    ranges.append(f"{start}-{prev}" if start != prev else str(start))
    return ", ".join(ranges)


def main() -> int:
    configure_console_encoding()

    parser = argparse.ArgumentParser(
        description="讀取 pdfs/ 資料夾內所有 PDF 檔案，按頁提取文字並標記純圖片掃描頁。"
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("pdfs"),
        help="來源 PDF 資料夾（預設：pdfs）",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("extracted_text"),
        help="輸出資料夾（預設：extracted_text）",
    )
    parser.add_argument(
        "--format",
        choices=("both", "json", "txt"),
        default="both",
        help="輸出格式：both（同時輸出 .json 與 .txt）、json 或 txt（預設：both）",
    )
    parser.add_argument(
        "--min-chars",
        type=int,
        default=20,
        help="判定為純圖片掃描頁的最低非空白字元數門檻（預設：20）",
    )
    args = parser.parse_args()

    input_dir: Path = args.input
    output_dir: Path = args.output

    if not input_dir.exists() or not input_dir.is_dir():
        print(f"錯誤：找不到來源資料夾 '{input_dir}'。", file=sys.stderr)
        return 1

    pdf_files = sorted(
        [p for p in input_dir.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"],
        key=lambda p: str(p).lower(),
    )

    if not pdf_files:
        print(f"提示：在 '{input_dir}' 資料夾中找不到任何 PDF 檔案。")
        return 0

    output_dir.mkdir(parents=True, exist_ok=True)

    summary_files: list[dict[str, Any]] = []
    failed_files: list[dict[str, str]] = []
    total_pages_all = 0
    total_scanned_pages_all = 0

    print(f"開始處理 {len(pdf_files)} 份 PDF 檔案（來源：{input_dir}/ -> 輸出：{output_dir}/）...\n")

    for index, pdf_path in enumerate(pdf_files, start=1):
        rel_path = pdf_path.relative_to(input_dir)
        out_subdir = output_dir / rel_path.parent
        out_subdir.mkdir(parents=True, exist_ok=True)
        stem = pdf_path.stem

        try:
            result = extract_single_pdf(pdf_path, min_chars=args.min_chars)
            result["relative_path"] = str(rel_path).replace("\\", "/")

            written_outputs: list[str] = []
            if args.format in ("both", "json"):
                json_path = out_subdir / f"{stem}.json"
                write_json_output(result, json_path)
                written_outputs.append(json_path.name)
            if args.format in ("both", "txt"):
                txt_path = out_subdir / f"{stem}.txt"
                write_txt_output(result, txt_path)
                written_outputs.append(txt_path.name)

            total_pages = result["total_pages"]
            scanned = result["scanned_image_pages"]
            blanks = result["blank_pages"]
            total_pages_all += total_pages
            total_scanned_pages_all += len(scanned)

            status_note = (
                f"⚠ 發現 {len(scanned)} 頁純圖片掃描頁（頁碼：{format_page_ranges(scanned)}）"
                if scanned
                else "正常（無純圖片掃描頁）"
            )
            print(f"[{index:02d}/{len(pdf_files):02d}] {rel_path} | 共 {total_pages} 頁 | {status_note}")

            summary_files.append(
                {
                    "source_file": str(rel_path).replace("\\", "/"),
                    "total_pages": total_pages,
                    "scanned_image_pages": scanned,
                    "scanned_image_page_ranges": format_page_ranges(scanned),
                    "blank_pages": blanks,
                    "outputs": written_outputs,
                }
            )
        except Exception as exc:
            print(f"[{index:02d}/{len(pdf_files):02d}] {rel_path} | 錯誤：{exc}", file=sys.stderr)
            failed_files.append(
                {
                    "source_file": str(rel_path).replace("\\", "/"),
                    "error": str(exc),
                }
            )

    files_with_scanned = [f for f in summary_files if f["scanned_image_pages"]]

    summary_payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "input_dir": str(input_dir),
        "output_dir": str(output_dir),
        "output_format": args.format,
        "min_chars_threshold": args.min_chars,
        "total_pdfs": len(pdf_files),
        "succeeded_pdfs": len(summary_files),
        "failed_pdfs": len(failed_files),
        "total_pages": total_pages_all,
        "total_scanned_image_pages": total_scanned_pages_all,
        "files_with_scanned_pages_count": len(files_with_scanned),
        "files_with_scanned_pages": [
            {
                "source_file": f["source_file"],
                "total_pages": f["total_pages"],
                "scanned_image_pages": f["scanned_image_pages"],
                "scanned_image_page_ranges": f["scanned_image_page_ranges"],
            }
            for f in files_with_scanned
        ],
        "files": summary_files,
        "errors": failed_files,
    }

    summary_json_path = output_dir / "_extraction_summary.json"
    summary_json_path.write_text(
        json.dumps(summary_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    report_lines = [
        "PDF 文字提取及純圖片掃描頁檢查報告",
        f"產生時間：{summary_payload['generated_at']}",
        f"處理檔案數：{len(summary_files)} / {len(pdf_files)}（失敗：{len(failed_files)}）",
        f"累計總頁數：{total_pages_all} 頁",
        f"累計純圖片掃描頁／無文字圖形頁：{total_scanned_pages_all} 頁（分佈於 {len(files_with_scanned)} 份檔案）",
        "=" * 60,
        "",
    ]

    if files_with_scanned:
        report_lines.append("【需特別留意：含純圖片掃描頁之檔案與頁碼】")
        for item in files_with_scanned:
            report_lines.append(
                f"- {item['source_file']}（共 {item['total_pages']} 頁）："
                f"第 {item['scanned_image_page_ranges']} 頁（共 {len(item['scanned_image_pages'])} 頁）"
            )
    else:
        report_lines.append("所有 PDF 均成功提取文字，未發現純圖片掃描頁。")

    if failed_files:
        report_lines.append("")
        report_lines.append("【讀取失敗檔案】")
        for err in failed_files:
            report_lines.append(f"- {err['source_file']}：{err['error']}")

    report_txt_path = output_dir / "_scanned_pages_report.txt"
    report_txt_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print("\n" + "=" * 60)
    print(f"提取完成！成功：{len(summary_files)} 份，失敗：{len(failed_files)} 份，共 {total_pages_all} 頁。")
    if files_with_scanned:
        print(f"⚠ 提醒：以下 {len(files_with_scanned)} 份檔案偵測到純圖片掃描頁（共 {total_scanned_pages_all} 頁）：")
        for item in files_with_scanned:
            print(
                f"  - {item['source_file']}：第 {item['scanned_image_page_ranges']} 頁"
                f"（{len(item['scanned_image_pages'])}/{item['total_pages']} 頁）"
            )
    else:
        print("未偵測到純圖片掃描頁。")
    print(f"彙整報告已儲存至：{summary_json_path} 及 {report_txt_path}")

    return 0 if not failed_files else 2


if __name__ == "__main__":
    raise SystemExit(main())
