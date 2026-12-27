# 普通话音视频转文字｜Mandarin Speech-to-Text

Transcribe Mandarin recordings, podcasts, meetings, and videos with speaker labels, timestamps, subtitles, and transcript review.

## 这是什么

手里有段录音或视频，想把里面的话留下来，就交给 `audio-transcribe`。它帮 Agent 把普通话会议、访谈、播客、课程和个人录音转成文字稿或字幕，也能核验已有的自动稿。优先使用已有稿和本机现成能力，交付前由大模型结合上下文检查全文。

## 这些音视频都可以转

- **会议和访谈**：“把这段录音转成带说话人和时间戳的文字稿。”方便按人查找发言，或回到音频里核对某句话。
- **播客和课程**：“这期播客帮我转成可读的纯文本。”把需要反复拖进度条的内容变成能搜索、能标记的文字，后续查资料时更方便。
- **视频字幕**：“给这段视频做一份 SRT 字幕。”也可以指定 VTT 或 JSON，把时间信息和文本按后续要用的格式交出来。
- **核对已有自动稿**：“我有音频和自动字幕，帮我核一下人名、术语和听错的地方。”利用现成稿件继续校对，让最容易出错的部分有原音可查。

说清楚要不要区分说话人、要什么格式即可；不指定时，默认交付可读纯文本。

## 使用时会怎么做

1. 核对素材和已有文字稿。已有稿能覆盖需求时，直接校对。
2. 需要转写时优先使用本机可用且不新增费用的方案。默认不加热词，按需区分说话人。
3. 对存疑片段回听，必要时用少量可信专名或另一引擎补转，保留无热词版本作对照。
4. 每份交付稿都由大模型结合上下文全文终校。听不清的地方明确标注，先交稿。
5. 仅在用户要求比较、效果不足或额度影响选择时查询评测和费用。

上传第三方云端或产生新费用前须获授权。技能本身不附带模型，识别、分人和时间精度取决于可用工具。可复制 [本机配置示例](local-config.example.md) 为 `local-config.md`，只记录本机验证过的入口。

## 普通话选型

[`references/asr-benchmarks.md`](references/asr-benchmarks.md) 只保存普通话网络内容、会议、访谈、播客和专业领域的评测入口，不保存会过期的模型排名、价格和额度。需要比较时再核验。

## 安装

Claude Code：

```bash
mkdir -p ~/.claude/skills
git clone https://github.com/ruodou233/audio-transcribe.git ~/.claude/skills/audio-transcribe
```

Codex：

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/ruodou233/audio-transcribe.git ~/.agents/skills/audio-transcribe
```

也可以 `npx skills add ruodou233/audio-transcribe -g`；其他 skill 见 [agentops-skills](https://github.com/ruodou233/agentops-skills) 目录。

安装后可以直接说：“把这个播客转成带说话人和时间戳的文字稿。”

## 在 Apple 芯片 Mac 上本地运行

下面的脚本生成带分段时间的**初稿**。大模型全文终校和字幕整理由使用技能的 Agent 完成。其他平台可以按 SKILL.md 使用已有识别工具。脚本读取本地文件的第一条音轨，不上传录音。

在技能仓库根目录操作。需要 FFmpeg、Python 3.12 和 uv。首次运行默认下载约 1.6 GB 的千问模型，已有完整本地模型时可传 `--model /path/to/model` 并设置 `HF_HUB_OFFLINE=1`。

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python scripts/transcribe.py "录音.m4a" -o output/first
```

### 可选的说话人识别

使用 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 提供的 pyannote 3.0 语音分段模型和 CAM++ 声音特征模型，保留重叠时间段。模型单独下载，各自遵循上游许可。下面的示例在 macOS 上校验文件后再解压。

```bash
set -e
uv pip install --python .venv/bin/python sherpa-onnx==2.0.4
mkdir -p models
curl -fL https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2 -o models/seg.tar.bz2
curl -fL https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx -o models/camp.onnx
echo '24615ee884c897d9d2ba09bb4d30da6bb1b15e685065962db5b02e76e4996488  models/seg.tar.bz2' | shasum -a 256 -c -
echo 'e6af4d4c444f3dab01d991bb9b7d5af98eb979e329f6c8880a19d5553561ed25  models/camp.onnx' | shasum -a 256 -c -
tar -xOf models/seg.tar.bz2 sherpa-onnx-pyannote-segmentation-3-0/model.onnx > models/segmentation.onnx
.venv/bin/python scripts/transcribe.py "录音.m4a" --diarize models --speakers 2 -o output/dialogue
```

已知双人时用上例。人数未知时省去 `--speakers 2`，抽听确认自动聚类结果。单人省去两个参数。长录音分人会占用更多内存，必要时分段并重新核对跨段身份，编号只在单次运行内有效。

### 复核与输出

默认不加热词。只有核对特定片段时才传 `--hotword`，可重复。下例重听第 12 至 25 秒，保留相对原文件的时间位置。

```bash
.venv/bin/python scripts/transcribe.py "录音.m4a" --clip 12000 25000 --hotword "示例专名" -o output/recheck
```

每次使用新目录。进程失败或存在 `INCOMPLETE` 时不要把部分结果当作完整初稿。

- `audio.draft.txt` 显示片段起点（秒）和初稿。
- `audio.draft.jsonl` 每行一段，边界单位为毫秒，精度为片段级。检查空白、重复、混合声音及切点。多个声音时 `speaker` 留空，单个声音占检测发声时长至少 75% 才给 `primary_hint`，不能据此归属整段话。
- 开启分人时另存 `audio.turns.json`，用于回查短答和重叠。时间覆盖完整仍可能漏词，需要结合原声终校。

运行基础测试用 `.venv/bin/python -m unittest discover -s tests`。本地音频、模型和输出勿提交。

<!-- skill-support -->
<a id="skill-help"></a>

## 联系与反馈

> 我在用[错误乱码](https://github.com/ruodou233#找到我)免费分享的「[音视频转文字](https://github.com/ruodou233/audio-transcribe)」。有建议、需要帮助，或者想定制新功能，都可以让 AI 帮你[反馈](https://github.com/ruodou233/audio-transcribe/issues/new)或提交 PR。

<details>
<summary>联系方式和更新设置</summary>

小红书「错误乱码」 · 微信公众号「能工智人错误乱码」 · B 站「若逗道人」

[版本](https://github.com/ruodou233/audio-transcribe/tags) · [更新说明](https://github.com/ruodou233/audio-transcribe/releases)　发现新版时，助手会简述变化，问你要不要更新。平时不额外提示版本。想自动检查，可以告诉助手“以后用时帮我查新版”。说“不再提示和检查”即可关闭。支持 Python 3.9+ 的助手可在技能目录运行 `python3 -I scripts/skill_update.py --online`，读取 GitHub 公开版本清单，缓存 24 小时。GitHub 能看到请求来源。脚本不上传对话或本地文件，也不自动安装。

</details>
<!-- /skill-support -->

## License

MIT
