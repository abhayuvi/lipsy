"""Stage 3: English to Spanish with offline opus-mt (CTranslate2), keeping n-best output."""

from __future__ import annotations

from ..errors import UserError
from .base import StageContext

HYPOTHESES = 6


def run(ctx: StageContext) -> None:
    import ctranslate2
    import sentencepiece

    model_dir = ctx.settings.translate_dir
    if not (model_dir / "model.bin").exists():
        raise UserError(f"Translation model missing: {model_dir}. Run download_models.sh")
    segments = ctx.read("asr", "segments.json")
    source = sentencepiece.SentencePieceProcessor(model_file=str(model_dir / "source.spm"))
    target = sentencepiece.SentencePieceProcessor(model_file=str(model_dir / "target.spm"))
    translator = ctranslate2.Translator(str(model_dir), device="cpu")

    tokens = [source.encode(s["text"], out_type=str) for s in segments]
    ctx.log("translating", segments=len(segments), hypotheses=HYPOTHESES)
    results = translator.translate_batch(
        tokens, beam_size=HYPOTHESES, num_hypotheses=HYPOTHESES, return_scores=True,
        repetition_penalty=1.1, max_decoding_length=256,
    )

    output = []
    for seg, toks, res in zip(segments, tokens, results, strict=True):
        candidates = []
        for hypothesis, score in zip(res.hypotheses, res.scores, strict=True):
            text = target.decode(hypothesis).strip()
            if text and text not in [c["text"] for c in candidates]:
                candidates.append({"text": text, "score": round(float(score), 4)})
        if not candidates:
            raise UserError(f"Translation produced nothing for: {seg['text']!r}")
        ctx.log("translation", index=seg["index"], source=seg["text"], source_tokens=toks,
                candidates=candidates)
        output.append({**seg, "translation": candidates[0]["text"], "candidates": candidates})
    ctx.write("translations.json", output)
    ctx.progress(1.0)
