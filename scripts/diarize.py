"""Optional local speaker segmentation. Keep concurrent turns intact."""
from pathlib import Path


def diarize(samples, model_dir: Path, speakers=None):
    import sherpa_onnx as so

    segmentation = model_dir / "segmentation.onnx"
    embedding = model_dir / "camp.onnx"
    for path in (segmentation, embedding):
        if not path.is_file():
            raise FileNotFoundError(f"缺少分人模型 {path}")
    config = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            so.OfflineSpeakerSegmentationPyannoteModelConfig(
                str(segmentation), window_shift_ratio=0.3
            ), num_threads=4
        ),
        embedding=so.SpeakerEmbeddingExtractorConfig(str(embedding), num_threads=4),
        clustering=so.FastClusteringConfig(num_clusters=speakers or -1),
    )
    pipeline = so.OfflineSpeakerDiarization(config)
    if pipeline.sample_rate != 16000:
        raise ValueError("分人模型需使用 16 kHz 采样率")
    result = pipeline.process(samples)
    duration = round(len(samples) / 16)
    turns = []
    for item in result.sort_by_start_time():
        start = max(0, round(item.start * 1000))
        end = min(duration, round(item.end * 1000))
        if end > start:
            turns.append(dict(start_ms=start, end_ms=end, speaker=f"S{item.speaker + 1}"))
    return turns
