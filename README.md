# fishaudio-tts

[繁體中文](README.md) | [简体中文](README.zh-CN.md)

專為 **中文語音合成（繁體中文 / 簡體中文）** 強化的 [Fish Audio](https://fish.audio/?fpr=byxut3) Text-to-Speech (TTS) **Agent Skill 與 Python CLI 工具組**。

在原本 Fish Audio API 的基礎上，本專案針對中文場景最常見的痛點進行深度強化：**多音字誤讀、繁簡詞彙與台灣/大陸讀音差異、四位數年份唸法、情緒與語氣控制、多人對話排演、長文分段、以及送出計費前的 `--dry-run` 完整防呆檢查**。

> [!TIP]
> **註冊 Fish Audio 並取得 API Key：**
> 歡迎透過專屬連結註冊 👉 **[https://fish.audio/?fpr=byxut3](https://fish.audio/?fpr=byxut3)**
> 註冊後於控制台產生 `FISH_API_KEY` 即可開始使用（此為 Affiliate 推廣連結，透過此連結註冊不會增加您的任何費用，並能支持本開源專案持續維護）。

---

## 為什麼需要這個 Skill / 工具組？

直接使用 TTS API 處理中文腳本時，經常會遇到以下問題：

1. **多音字容易唸錯**：「銀行還款，行長說這件事很重要」中的「行、還、長、重」常因上下文判斷失誤而讀錯；只標單一字有時還會連帶讓旁邊的字變調。
2. **台灣與大陸習慣讀音不同**：例如「伺服器、軟體、演算法、垃圾、蝸牛、研究、企業、微軟、瀏覽器」等，直接合成常出現不符合目標受眾習慣的讀音。
3. **數字與年份唸法不自然**：如 `2026年` 常被唸成「兩千零二十六年」而非「二零二六年」。
4. **情緒平淡、缺乏戲劇張力**：不知道如何在 S2 / Drama-3 模型中正確下達 `[happy]`、`[whispering]`、`[sighing]`、`[emphasis]` 或自然語言導演指令，甚至誤改原稿文字。
5. **誤送計費請求或覆蓋檔案**：長文沒分段直接送出、參數拼錯靜默 fallback、或不小心覆蓋原始文字檔。

本專案把這整套中文配音工程標準化，讓開發者與 AI Agent 都能穩定產出自然、準確的中文語音。

---

## 核心強化功能

### 一、中文多音字與發音精準控制（繁簡雙通）

#### 1. 內建雙語音字典（自動載入 + 送前精簡）
只要文字包含漢字（且 `--language` 非 `ja`），`scripts/tts.py` 會自動載入內建字典（同時收錄**台灣繁體**與**簡體**詞條，無需先轉簡體即可直接使用 `--language zh-TW`）：

- **`dictionaries/zh-custom.json`**：精選台灣常用詞與科技/商業/新聞詞彙（如 `伺服器`、`微軟`、`演算法`、`資料夾`、`數位`、`機率`、`瀏覽器`、`供應鏈`、`成長率`、`勝率`、`良率`、`角色`、`氣氛`、`氛圍`、`垃圾 (le4 se4)`、`蝸牛 (wo1)`、`企業 (qi4 ye4)`、`研究 (yan2 jiu4)`、`廣播/直播/播放 (bo1)`、`綜藝/綜合 (zong1)`、`包括 (kuo4)`、`部署 (bu4 shu3)`），並含防誤傷 guard keys 與別名規則（如 `SpaceX` → `Space X`）。
- **`dictionaries/zh-polyphones.json`**：基於 `phrase-pinyin-data` 與 `jieba` 詞頻建置的高頻多音字詞庫（支援簡體與 `s2tw` 繁體），並已過濾容易造成邊界誤判的虛詞與雙字陷阱。
- **送前精簡（Prune-before-send）**：`tts.py` 會在送出前驗證字典格式，並自動裁剪成**僅包含本次文本實際命中的規則**，大幅節省請求大小。
- **行內音素展開（`--expand-dictionary`）**：可選擇將命中的中文規則直接展開為逐字 `<|phoneme_start|>syl<|phoneme_end|>` 標籤插入文本中（會自動跳過 `[情緒標籤]` 與 `<|...|>` 系統標籤，避免誤傷標籤文字）。

#### 2. 自建個人台灣讀音字典（`scripts/build_zh_tw_dict.py`）
若需要更完整的台灣國語讀音覆蓋，可使用 `scripts/build_zh_tw_dict.py` 搭配《兩岸常用詞典》（`兩岸詞典.csv`）自行生成 `~/.config/fishaudio-tts/zh-tw-readings.json`，支援 `--skip-char-reading` 過濾過度規範的讀音（例如 `播:bo4,综:zong4,蜗:gua1`）。

#### 3. 多音字掃描與整詞標記（`scripts/pinyin_tag.py`）
針對字典未涵蓋、需依上下文判斷的多音字，提供安全且精準的半自動工作流：

- `years` / `simplify`：將四位數年份轉為逐字唸法（如 `2026年` → `二零二六年`），`simplify` 可同時進行繁轉簡並保留台灣詞彙長度。
- `scan`：結合 `pypinyin`、OpenCC 與內建常見易錯字監視清單（如 `還/還、得、行、長/長、重、樂/樂、覺/覺、差、曾、著/着、地` 等），列出疑似多音字位置與上下文。
- `apply`：支援以 `--set 位置=拼音` 進行標記，**預設自動展開標記整個 2～4 字詞**（例如標記「銀行」的「行」，會連同「銀」一起標成 `yin2 hang2`），避免實測中僅標單字導致相鄰字讀音走樣的問題；亦可加 `--only-chosen` 僅標指定字。
- `split`：超過約 10,000 字的長文可依句讀與換行自動切分（`--max-chars 3000`），確保分段合成後可無縫拼接。

---

### 二、情緒控制、語氣與多人對話強化

#### 1. 模型選擇指南
| 需求情境 | 建議模型 | 備註 |
| - | - | - |
| 一般正式製作（預設） | `s2.1-pro` | 使用 `[bracket]` 方括號控制情緒與語氣 |
| 測試與原型驗證 | `s2.1-pro-free` | 免費額度測試用（無 TTFA / DPA 保證） |
| 高度戲劇張力、自然語言導演指令 | `drama-3` | 支援自由 `[direction]`、`<whisper>...</whisper>` 成對標籤與錄音局部修補 |
| 舊版相容 | `s2-pro` / `s1` | `s1` 使用 `(parentheses)` 圓括號語法，已棄用 |

#### 2. 情緒、語氣與自然音效標籤實戰
Fish Audio S2 系列支援 **64+ 種情緒、語氣與人聲效果標籤**（完整清單見 [references/emotion-control.md](references/emotion-control.md)），也支援自由英文自然語言描述（如 `[warm and happy]`）：

- **基礎情緒（24 種）**：`[happy]`、`[sad]`、`[angry]`、`[excited]`、`[calm]`、`[nervous]`、`[confident]`、`[surprised]`、`[satisfied]`、`[delighted]`、`[scared]`、`[worried]`、`[upset]`、`[frustrated]`、`[depressed]`、`[empathetic]`、`[embarrassed]`、`[disgusted]`、`[moved]`、`[proud]`、`[relaxed]`、`[grateful]`、`[curious]`、`[sarcastic]`
- **進階情緒（25 種）**：`[disdainful]`、`[unhappy]`、`[anxious]`、`[hysterical]`、`[indifferent]`、`[uncertain]`、`[doubtful]`、`[confused]`、`[disappointed]`、`[regretful]`、`[guilty]`、`[ashamed]`、`[jealous]`、`[envious]`、`[hopeful]`、`[optimistic]`、`[pessimistic]`、`[nostalgic]`、`[lonely]`、`[bored]`、`[contemptuous]`、`[sympathetic]`、`[compassionate]`、`[determined]`、`[resigned]`
- **語氣與重音控制（6 種）**：`[whispering]`（耳語）、`[soft tone]`（輕柔）、`[shouting]`（大喊）、`[screaming]`（尖叫）、`[in a hurry tone]`（急促）、`[emphasis]`（重讀緊接在後的詞語）
- **人聲效果與停頓**：`[laughing]`、`[chuckling]`、`[sighing]`、`[gasping]`、`[sobbing]`、`[crying loudly]`、`[groaning]`、`[panting]`、`[yawning]`、`[clear throat]`、`[break]`（短停頓）、`[long-break]`（長停頓）

**中文劇本範例（單人情緒 + 重音 + 停頓）：**
```text
[calm] 歡迎來到今天的節目。[break]
[excited] 這項新功能真的太厲害了，你一定要 [emphasis] 親自試試看！
[sighing] 不過說真的，[soft tone] 有時候慢下來也是一種選擇。
```

#### 3. 多人對話與導演防呆校對
- **多人對話**：重複傳入 `--voice VOICE_0 --voice VOICE_1`，並在劇本中為每句加上 `<|speaker:0|>`、`<|speaker:1|>`：
  ```text
  <|speaker:0|>[curious] 請問這份報告什麼時候會好？
  <|speaker:1|>[confident] 沒問題，今天下午三點前就會送到您手上。
  ```
- **確保原稿零誤改**：在加上所有情緒標籤與角色標籤後，執行：
  ```bash
  python3 scripts/pinyin_tag.py compare tagged.txt directed.txt --ignore-cues
  ```
  只要輸出 `IDENTICAL`，即可確認導演加戲過程沒有誤刪或改動任何一個中文字。

---

### 三、安全與防呆機制（`--dry-run`）

在實際發送任何計費請求前，務必加上 `--dry-run`。它不會連線、不扣款、也不需要 API Key，會為您檢查：
- 模型名稱、語速（`0.5-2.0`）、取樣率與音訊格式是否相容
- `<|speaker:N|>` 是否都有對應的 `--voice`
- 情緒標籤語法是否符合所選模型（例如 `s2.1-pro` 誤用圓括號會警告）
- 音素標籤 `<|phoneme_start|>...<|phoneme_end|>` 是否成對、音調數字是否合法、標籤內是否誤夾雜情緒符號
- 繁體/簡體內文與 `--language`（`zh-TW` / `zh-CN`）是否一致
- 字典實際命中的詞條預覽、總字數與 UTF-8 byte 預估
- 輸出路徑安全性（絕不覆蓋已存在的檔案或原始輸入檔）

---

## 安裝與快速開始

### 1. 環境需求
- Python 3.8+（已於 Python 3.12 測試通過）
- 僅執行 `scripts/tts.py`：**無需安裝任何第三方套件**（純標準函式庫；若有安裝 OpenCC 可額外啟用繁簡檢查）。
- 若要使用 `scripts/pinyin_tag.py` 或字典建置腳本，請安裝相依套件：

```bash
pip install -r requirements.txt
```

### 2. 設定 API Key
前往 [Fish Audio](https://fish.audio/?fpr=byxut3) 取得您的 API Key，並透過環境變數設定（切勿寫死在程式碼或提交至 Git）：

```bash
export FISH_API_KEY="your_api_key_here"
```

### 3. 執行範例

**步驟 A：先執行 `--dry-run` 檢查（不計費、免 API Key）**
```bash
python3 scripts/tts.py \
  --text "他帶著手機去銀行還款，行長說這件事很重要。" \
  --language zh-TW \
  --out output.mp3 \
  --dry-run
```

**步驟 B：確認摘要與字典命中無誤後，正式合成語音**
```bash
python3 scripts/tts.py \
  --text "他帶著手機去銀行還款，行長說這件事很重要。" \
  --language zh-TW \
  --out output.mp3
```

**進階：完整中文長劇本流程（掃描多音字 → 標記 → 檢查 → 合成）**
```bash
# 1. 保留繁體並轉換四位數年份唸法
python3 scripts/pinyin_tag.py years --text-file script.txt --out base.txt

# 2. 掃描疑似多音字
python3 scripts/pinyin_tag.py scan --text-file base.txt

# 3. 針對需要修正的索引標記拼音（範例）
python3 scripts/pinyin_tag.py apply --text-file base.txt --set 7=hang2 --set 8=huan2 --out tagged.txt

# 4. 加上情緒與多人標籤後，驗證原文無誤改
python3 scripts/pinyin_tag.py compare tagged.txt directed.txt --ignore-cues

# 5. Dry-run 檢查並正式合成
python3 scripts/tts.py --text-file directed.txt --language zh-TW --out final.mp3 --dry-run
python3 scripts/tts.py --text-file directed.txt --language zh-TW --out final.mp3
```

---

## 作為 Agent Skill 使用

本專案完整符合 Agent Skills 規範，可直接放入 Claude Code、Antigravity 或其他支援 Agent Skills 的工具目錄中（如 `~/.agents/skills/fishaudio-tts` 或專案 `.claude/skills/fishaudio-tts`）。AI Agent 會自動讀取 [SKILL.md](SKILL.md) 與 [references/](references/)，依序執行多音字檢查、導演情緒標記與 `--dry-run` 確認流程。

---

## 專案結構

```text
fishaudio-tts/
├── SKILL.md                  # Agent Skill 核心指令與完整中文配音工作流
├── README.md                 # 繁體中文說明文件
├── README.zh-CN.md           # 简体中文说明文档
├── requirements.txt          # pinyin_tag.py 與字典建置腳本所需套件
├── dictionaries/             # 內建繁簡雙語音字典與授權說明
│   ├── zh-custom.json        # 台灣常用詞、科技詞彙、口語讀音與 guard keys
│   ├── zh-polyphones.json    # 繁簡通用多音字詞庫
│   └── NOTICE.md             # 第三方字典資料授權聲明
├── references/               # Fish Audio API、情緒標籤、發音音素、Cookbook 文件
├── scripts/                  # 核心 CLI 工具（tts.py, pinyin_tag.py, fish_dict.py 等）
└── tests/                    # 單元測試
```

---

## 執行測試

```bash
python3 -m unittest discover -s tests
```

*(註：`tests/test_fish_dict.py` 中的字典建置測試需要 `pypinyin` 與 `opencc-python-reimplemented`；若環境未安裝會自動跳過。)*

---

## 授權與致謝

- 本專案採用 [MIT License](LICENSE) 開源釋出。
- 內建字典所使用之第三方資料來源與授權請參閱 [dictionaries/NOTICE.md](dictionaries/NOTICE.md)。
