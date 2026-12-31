# verify-content v3.11.0

Wayground 中文介面用語切換、相同 SHA-256、重新作答或經典模式補拍時，先讀[重做與截圖判定](references/repeated-preview.md)，以 scripts/repeat_check.py 交叉核對操作紀錄。

多份草稿線上回歸先讀[批次回歸與異常重試](references/online-batch.md)，以 scripts/regression_check.py 核對起訖草稿、教材版本、有效圖證與待驗項。

補齊教材或重新匯入時，先讀[短文與校園示意圖內嵌驗收](references/inline-material.md)。另存修正版，包含未改題在內全庫複驗。文字前綴模式搭配 scripts/inline_check.py。

跨題組、共用材料或草稿回歸須讀[六領域回歸驗收](references/regression.md)。逐題區分獨立作答與外附教材，分開驗收主持端正解、學生選取、正式得分與平台解析。

[平台實測指南](references/platform-preview.md)涵蓋實際匯入、草稿讀回、學生端逐項作答、解析比對、計分限制與證據清冊。

[自然與健康案例](references/science-health.md)涵蓋轉場、勾選錯位、棄用舊圖、補拍及預覽計分。可選用 Pillow 驗證已校準的單選標記。

[英數案例與逐項圖證驗收](references/preview-evidence.md)說明如何處理上一題殘影、補拍、模擬分數及未交卷。新預覽清冊使用 captureReview。

查核 Kahoot 或 Wayground（Quizizz）題庫時，啟用[跨領域題庫驗證](references/question-bank.md)，逐題逐選項，不抽查。用 Python 3 執行 scripts/bank_check.py 核對紀錄完整性。

3.2.0（2026-12-14） 影片 G1–G8、時效與科學模型查證、互動修正及複驗。各媒體查證有問題時啟用 [互動決策與影片驗收](references/video.md)，只查時不改。影片逐項追蹤版本與證據。

**多媒體內容查證 Skill**

`verify-content` 是一套面向 ChatGPT / Codex / Claude Code 等 Agent 工作流的事實查核規格，支援文字、網址、圖片、影片、音訊、PDF、Office 文件、Spreadsheet 與科學研究內容。

## 互動教材驗證
保留 Quick、Standard、Deep。Interactive 模式核對需求、物理模型、動態畫面和教學回饋。詳見 [操作說明](references/interactive.md)。使用 Python 3.10 以上，在技能目錄執行以下基準檢查，輸出到新目錄。

    python scripts/audit.py examples/models.json results

網頁測試另需 Playwright 與 Chromium。只執行已審閱的測試計畫，依教材調整選擇器、預期值與容差。

## 核心特色
- Atomic Claim Extraction
- 原始／官方來源優先
- Source Quality + Source Independence
- Citation Support Validation
- Counter-evidence Search
- Recency / Numerical / Causality / Extrapolation Check
- 九類 Verdict Labels
- High / Medium / Low Confidence
- Image / Video / Audio / Document Verification
- Scientific / Medical / Educational Verification
- Safe-to-share 修正版

## Repository

```text
verify-content/
├── SKILL.md
├── README.md
├── CHANGELOG.md
├── VERSION
├── LICENSE
├── references/
│   ├── source-quality.md
│   ├── verification-rubric.md
│   ├── scientific-evidence.md
│   ├── media-verification.md
│   ├── medical-safety.md
│   ├── output-template.md
│   └── workflow.md
└── examples/
    ├── text-fact-check.md
    ├── image-fact-check.md
    ├── science-claim.md
    ├── social-post.md
    └── teaching-content.md
```

## 快速使用
對 Agent 說：

```text
查證
```

並附上文章、網址、圖片、影片或文件。

也可以指定：

```text
用 verify-content Deep 模式查證這篇文章。
```

## 核心哲學
> 查證的核心不是搜尋，而是控制推論。

Evidence → Interpretation → Inference → Conclusion

## License
MIT
