# 香港中學外評報告（ESR）視覺化檢索系統

本專案整合 **21 間香港中學的校外評核報告（ESR）** 及 **3 份教育局視學周年報告研討會簡報（2022/23–2024/25）**，聚焦分析「**國民教育**」、「**國家安全教育**」及「**中華文化**」三個範疇，提取共 **211 筆**附有頁碼與段落出處的結構化紀錄，並提供互動式視覺化檢索網頁。

## 功能特色

- **一鍵快捷篩選**：快速切換正面評價（做得好）、負面評價／改善建議（做得不夠好）、評核要求、中華文化、課堂表現與學與教、升旗禮與儀式教育、內地交流與姊妹學校等常見情境。
- **多維度自由組合篩選**：支援評價類型、核心範疇、10 項教學場景次主題標籤（OR / AND 切換）、來源類型、單一學校鎖定及多關鍵字全文搜尋高亮。
- **即時聯動統計圖表**：4 張 KPI 指標卡及 3 張互動橫條圖（點擊圖表即可反選篩選）。
- **證據溯源與一鍵匯出**：每筆紀錄均保留學校名稱、頁碼／段落編號及原文關鍵引句，並支援匯出 CSV（Excel 相容 UTF-8）、Markdown 摘要報告及剪貼簿複製。

## 專案檔案說明

| 檔案 | 說明 |
|---|---|
| `index.html` | 互動視覺化檢索網頁（支援離線雙擊開啟及 GitHub Pages 發佈） |
| `dashboard_data.js` | 供前端網頁載入的資料檔（含 10 項次主題標籤） |
| `analysis_data.json` | 合併後的完整 211 筆結構化資料庫（唯一編號 `rec_0001`–`rec_0211`） |
| `batch_01.json` ～ `batch_03.json` | 分三批次提取的原始分析檔案 |
| `extract_pdfs.py` | PDF 逐頁文字提取與純圖片掃描頁偵測腳本 |
| `ocr_scanned_pages.py` / `win_ocr.ps1` | Windows `zh-Hant-HK` 本地 OCR 掃描頁文字補齊工具 |
| `merge_analysis.py` | 合併三批資料、檢查欄位完整性與繁體中文統一性的驗證腳本 |
| `build_dashboard.py` | 根據 `analysis_data.json` 重新標註次主題並更新 `dashboard_data.js` |
| `requirements.txt` | Python 套件需求（`pymupdf`） |
| `AGENTS.md.txt` | 專案分析守則與證據溯源規範 |

## 本地執行方式

1. **直接瀏覽網頁**：雙擊開啟 `index.html` 即可離線檢索全部 211 筆資料。
2. **更新分析資料後重建網頁資料**：
   ```powershell
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   .venv\Scripts\python merge_analysis.py
   .venv\Scripts\python build_dashboard.py
   ```
