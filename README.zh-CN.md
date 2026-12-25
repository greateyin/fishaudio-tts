# fishaudio-tts

[繁體中文](README.md) | [简体中文](README.zh-CN.md)

专为 **中文语音合成（简体中文 / 繁体中文）** 强化的 [Fish Audio](https://fish.audio/?fpr=byxut3) Text-to-Speech (TTS) **Agent Skill 与 Python CLI 工具组**。

在原生 Fish Audio API 的基础上，本项目针对中文场景最常见的痛点进行了深度强化：**多音字误读、简繁词汇与两岸读音差异、四位数年份念法、情绪与语气控制、多人对话排演、长文分段、以及发送计费请求前的 `--dry-run` 完整防呆检查**。

> [!TIP]
> **注册 Fish Audio 并获取 API Key：**
> 欢迎通过专属链接注册 👉 **[https://fish.audio/?fpr=byxut3](https://fish.audio/?fpr=byxut3)**
> 注册后在控制台生成 `FISH_API_KEY` 即可开始使用（此为 Affiliate 推广链接，通过此链接注册不会增加您的任何费用，并能支持本开源项目持续维护）。

---

## 为什么需要这个 Skill / 工具组？

直接使用 TTS API 处理中文脚本时，经常会遇到以下问题：

1. **多音字容易念错**：“银行还款，行长说这件事很重要”中的“行、还、长、重”常因上下文判断失误而读错；只标单个字有时还会连带让旁边的字变调。
2. **两岸习惯读音不同**：例如“伺服器/服务器、软件/软体、算法/演算法、垃圾、蜗牛、企业、研究”等，直接合成常出现不符合目标受众习惯的读音。
3. **数字与年份念法不自然**：如 `2026年` 常被念成“两千零二十六年”而非“二零二六年”。
4. **情绪平淡、缺乏戏剧张力**：不知道如何在 S2 / Drama-3 模型中正确下达 `[happy]`、`[whispering]`、`[sighing]`、`[emphasis]` 或自然语言导演指令，甚至误改原稿文字。
5. **误发计费请求或覆盖文件**：长文没分段直接送出、参数拼错静默回退、或不小心覆盖原始文本文件。

本项目将整套中文配音工程标准化，让开发者与 AI Agent 都能稳定产出自然、准确的中文语音。

---

## 核心强化功能

### 一、中文多音字与发音精准控制（简繁双通）

#### 1. 内置双语种字典（自动加载 + 发送前精简）
只要文本包含汉字（且 `--language` 非 `ja`），`scripts/tts.py` 会自动加载内置字典（同时收录**简体**与**繁体**词条，支持 `--language zh-CN` 与 `--language zh-TW`）：

- **`dictionaries/zh-custom.json`**：精选常用词、科技/商业/新闻词汇、口语读音覆盖（如 `垃圾 (le4 se4)`、`蜗牛 (wo1)`、`企业 (qi4 ye4)`、`研究 (yan2 jiu4)`、`广播/直播/播放 (bo1)`、`综艺/综合 (zong1)`、`包括 (kuo4)`、`部署 (bu4 shu3)`），并包含防误伤 guard keys 与别名规则（如 `SpaceX` → `Space X`）。
- **`dictionaries/zh-polyphones.json`**：基于 `phrase-pinyin-data` 与 `jieba` 词频构建的高频多音字词库（同时包含简体与 `s2tw` 繁体），已过滤容易造成边界误判的虚词与双字陷阱。
- **发送前精简（Prune-before-send）**：`tts.py` 会在发送前校验字典格式，并自动裁剪为**仅包含本次文本实际命中的规则**，大幅缩减请求体积。
- **行内音素展开（`--expand-dictionary`）**：可选择将命中的中文规则直接展开为逐字 `<|phoneme_start|>syl<|phoneme_end|>` 标签插入文本中（自动跳过 `[情绪标签]` 与 `<|...|>` 系统标签，避免误伤标签文字）。

#### 2. 自建扩展词典（`scripts/build_zh_tw_dict.py`）
如需针对台湾受众进一步扩展读音覆盖，可使用 `scripts/build_zh_tw_dict.py` 配合《两岸常用词典》（`两岸词典.csv`）生成 `~/.config/fishaudio-tts/zh-tw-readings.json`，支持 `--skip-char-reading` 过滤过度规范的读音（如 `播:bo4,综:zong4,蜗:gua1`）。

#### 3. 多音字扫描与整词标记（`scripts/pinyin_tag.py`）
针对字典未涵盖、需依赖上下文判断的多音字，提供安全且精准的半自动工作流：

- `years` / `simplify`：将四位数年份转为逐字念法（如 `2026年` → `二零二六年`），`simplify` 可同时进行繁转简并保持文本长度一致。
- `scan`：结合 `pypinyin`、OpenCC 与内置常见易错字监视清单（如 `还/還、得、行、长/長、重、乐/樂、觉/覺、差、曾、著/着、地` 等），列出疑似多音字位置与上下文。
- `apply`：支持以 `--set 位置=拼音` 进行标记，**默认自动展开标记整个 2～4 字词**（例如标记“银行”的“行”，会连同“银”一起标成 `yin2 hang2`），避免实测中仅标单字导致相邻字读音走样的问题；也可加 `--only-chosen` 仅标指定字。
- `split`：超过约 10,000 字的长文可按句读与换行自动切分（`--max-chars 3000`），分段合成后再无缝拼接。

---

### 二、情绪控制、语气与多人对话强化

#### 1. 模型选择指南
| 需求场景 | 推荐模型 | 说明 |
| - | - | - |
| 常规正式制作（默认） | `s2.1-pro` | 使用 `[bracket]` 方括号控制情绪与语气 |
| 测试与原型验证 | `s2.1-pro-free` | 免费测试用（无 TTFA / DPA 保障） |
| 强戏剧张力、自然语言导演指令 | `drama-3` | 支持自由 `[direction]`、`<whisper>...</whisper>` 成对标签与局部修补 |
| 旧版兼容 | `s2-pro` / `s1` | `s1` 使用 `(parentheses)` 圆括号语法，已弃用 |

#### 2. 情绪、语气与自然音效标签实战
Fish Audio S2 系列支持 **64+ 种情绪、语气与人声效果标签**（完整列表见 [references/emotion-control.md](references/emotion-control.md)），也支持自由英文自然语言描述（如 `[warm and happy]`）：

- **基础情绪（24 种）**：`[happy]`、`[sad]`、`[angry]`、`[excited]`、`[calm]`、`[nervous]`、`[confident]`、`[surprised]`、`[satisfied]`、`[delighted]`、`[scared]`、`[worried]`、`[upset]`、`[frustrated]`、`[depressed]`、`[empathetic]`、`[embarrassed]`、`[disgusted]`、`[moved]`、`[proud]`、`[relaxed]`、`[grateful]`、`[curious]`、`[sarcastic]`
- **进阶情绪（25 种）**：`[disdainful]`、`[unhappy]`、`[anxious]`、`[hysterical]`、`[indifferent]`、`[uncertain]`、`[doubtful]`、`[confused]`、`[disappointed]`、`[regretful]`、`[guilty]`、`[ashamed]`、`[jealous]`、`[envious]`、`[hopeful]`、`[optimistic]`、`[pessimistic]`、`[nostalgic]`、`[lonely]`、`[bored]`、`[contemptuous]`、`[sympathetic]`、`[compassionate]`、`[determined]`、`[resigned]`
- **语气与重音控制（6 种）**：`[whispering]`（耳语）、`[soft tone]`（轻柔）、`[shouting]`（大喊）、`[screaming]`（尖叫）、`[in a hurry tone]`（急促）、`[emphasis]`（重读紧接在后的词语）
- **人声效果与停顿**：`[laughing]`、`[chuckling]`、`[sighing]`、`[gasping]`、`[sobbing]`、`[crying loudly]`、`[groaning]`、`[panting]`、`[yawning]`、`[clear throat]`、`[break]`（短停顿）、`[long-break]`（长停顿）

**中文剧本示例（单人情绪 + 重音 + 停顿）：**
```text
[calm] 欢迎来到今天的节目。[break]
[excited] 这项新功能真的太厉害了，你一定要 [emphasis] 亲自试试看！
[sighing] 不过说真的，[soft tone] 有时候慢下来也是一种选择。
```

#### 3. 多人对话与导演防呆校对
- **多人对话**：重复传入 `--voice VOICE_0 --voice VOICE_1`，并在剧本中为每句加上 `<|speaker:0|>`、`<|speaker:1|>`：
  ```text
  <|speaker:0|>[curious] 请问这份报告什么时候会好？
  <|speaker:1|>[confident] 没问题，今天下午三点前就会送到您手上。
  ```
- **确保原稿零误改**：在加上所有情绪标签与角色标签后，运行：
  ```bash
  python3 scripts/pinyin_tag.py compare tagged.txt directed.txt --ignore-cues
  ```
  只要输出 `IDENTICAL`，即可确认导演加戏过程没有误删或改动任何一个中文字。

---

### 三、安全与防呆机制（`--dry-run`）

在发送任何计费请求前，务必加上 `--dry-run`。它不会联网、不扣费、也不需要 API Key，会为您检查：
- 模型名称、语速（`0.5-2.0`）、采样率与音频格式是否兼容
- `<|speaker:N|>` 是否都有对应的 `--voice`
- 情绪标签语法是否符合所选模型（例如 `s2.1-pro` 误用圆括号会发出警告）
- 音素标签 `<|phoneme_start|>...<|phoneme_end|>` 是否成对、声调数字是否合法、标签内是否误夹杂情绪符号
- 简繁正文与 `--language`（`zh-CN` / `zh-TW`）是否一致
- 字典实际命中的词条预览、总字数与 UTF-8 byte 预估
- 输出路径安全性（绝不覆盖已存在的文件或原始输入文件）

---

## 安装与快速开始

### 1. 环境要求
- Python 3.8+（已在 Python 3.12 测试通过）
- 仅运行 `scripts/tts.py`：**无需安装任何第三方包**（纯标准库；若安装 OpenCC 可额外启用简繁一致性检查）。
- 如需使用 `scripts/pinyin_tag.py` 或字典构建脚本，请安装依赖：

```bash
pip install -r requirements.txt
```

### 2. 配置 API Key
前往 [Fish Audio](https://fish.audio/?fpr=byxut3) 获取您的 API Key，并通过环境变量配置（切勿硬编码到代码或提交至 Git）：

```bash
export FISH_API_KEY="your_api_key_here"
```

### 3. 运行示例

**步骤 A：先运行 `--dry-run` 检查（不计费、免 API Key）**
```bash
python3 scripts/tts.py \
  --text "他带着手机去银行还款，行长说这件事很重要。" \
  --language zh-CN \
  --out output.mp3 \
  --dry-run
```

**步骤 B：确认摘要与字典命中无误后，正式合成语音**
```bash
python3 scripts/tts.py \
  --text "他带着手机去银行还款，行长说这件事很重要。" \
  --language zh-CN \
  --out output.mp3
```

**进阶：完整中文长剧本流程（扫描多音字 → 标记 → 校验 → 合成）**
```bash
# 1. 繁转简并转换四位数年份念法（若原稿已是简体，可用 years 子命令仅处理年份）
python3 scripts/pinyin_tag.py simplify --text-file script.txt --out base.txt

# 2. 扫描疑似多音字
python3 scripts/pinyin_tag.py scan --text-file base.txt

# 3. 针对需要修正的索引标记拼音（示例）
python3 scripts/pinyin_tag.py apply --text-file base.txt --set 7=hang2 --set 8=huan2 --out tagged.txt

# 4. 加上情绪与多人标签后，验证原文无误改
python3 scripts/pinyin_tag.py compare tagged.txt directed.txt --ignore-cues

# 5. Dry-run 检查并正式合成
python3 scripts/tts.py --text-file directed.txt --language zh-CN --out final.mp3 --dry-run
python3 scripts/tts.py --text-file directed.txt --language zh-CN --out final.mp3
```

---

## 作为 Agent Skill 使用

本项目完整符合 Agent Skills 规范，可直接放入 Claude Code、Antigravity 或其他支持 Agent Skills 的工具目录中（如 `~/.agents/skills/fishaudio-tts` 或项目 `.claude/skills/fishaudio-tts`）。AI Agent 会自动读取 [SKILL.md](SKILL.md) 与 [references/](references/)，依序执行多音字检查、导演情绪标记与 `--dry-run` 确认流程。

---

## 项目结构

```text
fishaudio-tts/
├── SKILL.md                  # Agent Skill 核心指令与完整中文配音工作流
├── README.md                 # 繁体中文说明文档
├── README.zh-CN.md           # 简体中文说明文档
├── requirements.txt          # pinyin_tag.py 与字典构建脚本所需依赖
├── dictionaries/             # 内置简繁双语种字典与授权说明
│   ├── zh-custom.json        # 常用词、科技词汇、口语读音与 guard keys
│   ├── zh-polyphones.json    # 简繁通用多音字词库
│   └── NOTICE.md             # 第三方字典数据授权声明
├── references/               # Fish Audio API、情绪标签、发音音素、Cookbook 文档
├── scripts/                  # 核心 CLI 工具（tts.py, pinyin_tag.py, fish_dict.py 等）
└── tests/                    # 单元测试
```

---

## 运行测试

```bash
python3 -m unittest discover -s tests
```

*(注：`tests/test_fish_dict.py` 中的字典构建测试需要 `pypinyin` 与 `opencc-python-reimplemented`；若环境未安装会自动跳过。)*

---

## 开源协议与致谢

- 本项目采用 [MIT License](LICENSE) 开源发布。
- 内置字典所使用的第三方数据来源与协议请参阅 [dictionaries/NOTICE.md](dictionaries/NOTICE.md)。
