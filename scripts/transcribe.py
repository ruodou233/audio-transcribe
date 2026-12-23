"""Local Mandarin draft generator. The calling agent performs the final review."""
import argparse
from collections import Counter
import json
import re
import subprocess
import tempfile
from pathlib import Path

RATE = 16000
MODEL = "mlx-community/Qwen3-ASR-1.7B-4bit"


def windows(samples, turns):
    """Partition audio without dropping quiet gaps or overlapping speech."""
    import numpy as np

    # Cut near changes of primary voice. Keep short/interleaved turns for review.
    boundaries = []
    last = None
    for t in turns:
        a, b = t["start_ms"] * 16, t["end_ms"] * 16
        if b - a < RATE * .8 or (last and b <= last[1]):
            continue
        if last and t["speaker"] != last[2]:
            boundaries.append((a + last[1]) // 2)
        last = (a, b, t["speaker"])
    start = 0
    for limit in boundaries + [len(samples)]:
        limit = min(limit, len(samples))
        if limit <= start or (limit < len(samples) and limit - start < RATE):
            continue
        while limit - start > 26 * RATE:
            # Find the quietest 100 ms near the end of this window.
            base = start + 19 * RATE
            block = samples[base:base + 6 * RATE].reshape(-1, RATE // 10)
            cut = base + int(np.argmin(np.mean(block ** 2, axis=1))) * 1600 + 800
            yield start, cut
            start = cut
        yield start, limit
        start = limit


def annotate(start, end, turns, text, requested):
    voices = Counter()
    for turn in turns:
        duration = min(turn["end_ms"], end) - max(turn["start_ms"], start)
        if duration > 0:
            voices[turn["speaker"]] += duration
    hint = None
    if len(voices) > 1:
        candidate, length = voices.most_common(1)[0]
        if length >= 0.75 * sum(voices.values()):
            hint = candidate
    flags = []
    if requested and not voices:
        flags.append("unknown")
    if len(voices) > 1:
        flags.append("multiple_voices")
    if not text:
        flags.append("empty")
    if re.search(r"(.{1,12})\1{5,}", text):
        flags.append("repetition")
    return dict(start_ms=start, end_ms=end,
                speaker=next(iter(voices)) if len(voices) == 1 else None,
                primary_hint=hint, text=text, source="qwen3-asr", flag=flags or None)


def parse(argv=None):
    p = argparse.ArgumentParser(description="生成本地转写初稿，需由大模型全文终校")
    p.add_argument("audio", type=Path)
    p.add_argument("-o", "--output", required=True, type=Path, help="新建输出目录")
    p.add_argument("--model", default=MODEL, help="千问本地目录或 MLX 模型名")
    p.add_argument("--diarize", type=Path, metavar="DIR", help="启用分人并指定模型目录")
    p.add_argument("--speakers", type=int, help="已知人数，至少两人")
    p.add_argument("--clip", nargs=2, type=int, metavar=("START_MS", "END_MS"))
    p.add_argument("--hotword", action="append", default=[], help="仅限局部复核，可重复")
    args = p.parse_args(argv)
    if args.speakers is not None and (not args.diarize or args.speakers < 2):
        p.error("--speakers 需要 --diarize，且人数至少为 2")
    if args.clip and not 0 <= args.clip[0] < args.clip[1]:
        p.error("片段起止毫秒无效")
    if args.hotword and not args.clip:
        p.error("热词仅用于 --clip 局部复核")
    if not args.audio.is_file() or args.output.exists():
        p.error("需要本地输入文件和未占用的输出目录")
    return args


def run(args):
    import numpy as np
    from diarize import diarize

    offset = args.clip[0] if args.clip else 0
    with tempfile.TemporaryDirectory() as tmp:
        pcm = Path(tmp) / "audio.pcm"
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
               "-i", str(args.audio.resolve()), "-map", "0:a:0"]
        if args.clip:
            cmd += ["-ss", str(offset / 1000), "-t", str((args.clip[1] - offset) / 1000)]
        subprocess.run(cmd + ["-ac", "1", "-ar", str(RATE), "-f", "f32le", str(pcm)],
                       check=True)
        if not pcm.stat().st_size:
            raise ValueError("未解码到音频，请核对时间范围")
        samples = np.memmap(pcm, dtype="<f4", mode="c")
        turns = diarize(samples, args.diarize, args.speakers) if args.diarize else []
        from mlx_audio.stt.utils import load_model
        import mlx.core as mx

        model = load_model(args.model)
        args.output.mkdir(mode=0o700, parents=True)
        pending = args.output / "INCOMPLETE"
        pending.touch()
        if args.diarize:
            absolute = [dict(t, start_ms=t["start_ms"] + offset, end_ms=t["end_ms"] + offset)
                        for t in turns]
            (args.output / "audio.turns.json").write_text(json.dumps(absolute), encoding="utf8")
        options = {"hotwords": args.hotword} if args.hotword else {}
        with (args.output / "audio.draft.jsonl").open("w", encoding="utf8") as data, \
             (args.output / "audio.draft.txt").open("w", encoding="utf8") as draft:
            for a, b in windows(samples, turns):
                clip = np.asarray(samples[a:b])
                text = ""
                if np.max(np.abs(clip)) > 0:
                    result = model.generate(clip, language="Chinese", repetition_penalty=1.08,
                                            max_tokens=int(len(clip) / RATE * 10 + 25), **options)
                    text = result.text.strip()
                    mx.clear_cache()
                row = annotate(round(a/16), round(b/16), turns, text, bool(args.diarize))
                row["start_ms"] += offset
                row["end_ms"] += offset
                print(json.dumps(row, ensure_ascii=False), file=data, flush=True)
                label = ""
                if args.diarize:
                    hint = row["primary_hint"]
                    label = (row["speaker"] or (f"主声{hint}·多人待核" if hint else "待核")) + " "
                print(f'[{row["start_ms"]/1000:.3f}] {label}{text}', file=draft)
        pending.unlink()
        print(f"初稿已生成，仍需全文终校：{args.output}")


if __name__ == "__main__":
    run(parse())
