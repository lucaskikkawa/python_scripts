#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
find_keyword_in_audio_gpu.py
- Transcreve com Whisper (PyTorch) NA GPU (CUDA).
- Progresso por chunks de áudio.
- Detecta "palavra-chave"/"senha"/"keyword" e, quando possível, extrai o valor.
- (NOVO) Sempre salva a TRANSCRIÇÃO COMPLETA em JSON (por padrão: <nome_do_áudio>.json).
"""

import argparse, os, sys, json, re, math, tempfile
from typing import List, Dict, Any

def log(msg: str):
    print(msg, flush=True)

def fmt_ts(sec: float) -> str:
    sec = int(round(float(sec)))
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"

# --------------------- Padrões para anúncio/menção de palavra-chave ---------------------
KEY_ANNOUNCE_PATTERNS = [
    r"\bpalavra[- ]?chave\b(?:[^a-zA-Zà-úÀ-Ú0-9]+|\s)+(?:é|eh|e)\s+[\"“']?([a-zA-Zà-úÀ-Ú0-9_-]+)",
    r"\ba\b\s*palavra[- ]?chave\s*(?:de\s*hoje|desta\s*aula|do\s*dia)?\s*(?:é|eh|e)\s+[\"“']?([a-zA-Zà-úÀ-Ú0-9_-]+)",
    r"\banote\b.*\bpalavra[- ]?chave\b[^a-zA-Zà-úÀ-Ú0-9]+[\"“']?([a-zA-Zà-úÀ-Ú0-9_-]+)",
    r"\bkeyword\b\s*(?:is|=)\s*[\"“']?([a-zA-Zà-úÀ-Ú0-9_-]+)",
    r"\bsenha\b\s*(?:é|eh|e)\s*[\"“']?([a-zA-Zà-úÀ-Ú0-9_-]+)",
]
MENTION_PATTERNS = [r"\bpalavra[- ]?chave\b", r"\bsenha\b", r"\bkeyword\b"]

def detect_keyword_from_text(text: str) -> str:
    for pat in KEY_ANNOUNCE_PATTERNS:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            return m.group(1)
    return ""

def any_mention(text: str) -> bool:
    for pat in MENTION_PATTERNS:
        if re.search(pat, text, flags=re.IGNORECASE):
            return True
    return False

def find_explicit_keywords(text: str, keywords: List[str]) -> List[str]:
    hits, t = [], text.lower()
    for kw in keywords:
        k = kw.strip().lower()
        if k and re.search(rf"(?<!\w){re.escape(k)}(?!\w)", t):
            hits.append(kw.strip())
    return hits

# --------------------- Transcrição (GPU, por chunks) ---------------------
def transcribe_gpu_chunked(audio_path: str, model_name: str, language: str,
                           chunk_secs: int, progress: bool = True) -> tuple[list[dict[str, Any]], float]:
    import torch, whisper, os, math, tempfile
    from tqdm.auto import tqdm
    from pydub import AudioSegment

    if not torch.cuda.is_available():
        log("ERRO: CUDA indisponível. Instale o PyTorch com CUDA (cu121) conforme instruções.")
        sys.exit(1)

    log(f"🔹 Carregando modelo Whisper '{model_name}' na GPU...")
    model = whisper.load_model(model_name, device="cuda")
    log("✅ Modelo carregado.")

    log("🔹 Lendo áudio e preparando chunks...")
    audio = AudioSegment.from_file(audio_path)
    total_ms = len(audio)
    total_secs = total_ms / 1000.0
    log(f"▶️ Duração do áudio: ~{int(total_secs)}s")

    pbar = tqdm(total=math.ceil(total_secs), desc="Transcrevendo (GPU, por chunks)", unit="s", disable=(not progress))

    segments: List[Dict[str, Any]] = []
    offset_ms = 0
    while offset_ms < total_ms:
        end_ms = min(offset_ms + chunk_secs * 1000, total_ms)
        chunk = audio[offset_ms:end_ms]

        # FIX Windows: NamedTemporaryFile mantém handle aberto; use mkstemp e feche.
        fd, tmp_path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            # Opcional: deixar mais leve
            # chunk = chunk.set_channels(1).set_frame_rate(16000)
            chunk.export(tmp_path, format="wav")
            result = model.transcribe(tmp_path, language=language, fp16=True, verbose=False)
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass

        for seg in result.get("segments", []):
            start = float(seg["start"]) + (offset_ms / 1000.0)
            end = float(seg["end"]) + (offset_ms / 1000.0)
            segments.append({"start": start, "end": end, "text": seg["text"].strip()})

        prev = math.ceil(offset_ms / 1000.0)
        curr = math.ceil(end_ms / 1000.0)
        pbar.update(max(0, curr - prev))

        offset_ms = end_ms

    pbar.close()
    log(f"✅ Transcrição concluída. Segmentos: {len(segments)}")
    return segments, total_secs

# --------------------- Detecção nas legendas ---------------------
def run_detection(segments: List[Dict[str, Any]], explicit_keywords: List[str], progress: bool = True):
    from tqdm.auto import tqdm
    detections = []
    bar = tqdm(total=len(segments), desc="Analisando segmentos", unit="seg", disable=(not progress))
    for s in segments:
        text = s["text"]

        kw = detect_keyword_from_text(text)
        if kw:
            detections.append({
                "timestamp": s["start"],
                "timestamp_str": fmt_ts(s["start"]),
                "text": text,
                "keyword": kw,
                "type": "palavra-chave anunciada"
            })
            bar.update(1)
            continue

        if any_mention(text):
            detections.append({
                "timestamp": s["start"],
                "timestamp_str": fmt_ts(s["start"]),
                "text": text,
                "keyword": None,
                "type": "menção sem valor"
            })

        hits = find_explicit_keywords(text, explicit_keywords) if explicit_keywords else []
        if hits:
            detections.append({
                "timestamp": s["start"],
                "timestamp_str": fmt_ts(s["start"]),
                "text": text,
                "keywords_found": hits,
                "type": "encontro de keywords fornecidas"
            })

        bar.update(1)
    bar.close()
    return detections

# --------------------- Salvar transcrição completa ---------------------
def save_transcript_json(path: str, segments: List[Dict[str, Any]]):
    data = {
        "segments_count": len(segments),
        "segments": segments,
        "text": " ".join(s["text"] for s in segments).strip()
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# --------------------- CLI ---------------------
def main():
    ap = argparse.ArgumentParser(description="Transcrição na GPU (Whisper/PyTorch) com progresso e detecção de 'palavra-chave'.")
    ap.add_argument("--audio", required=True, help="Caminho do áudio (mp3, wav, m4a...)")
    ap.add_argument("--model", default="small", help="tiny/base/small/medium/large-v3 (GPU)")
    ap.add_argument("--language", default="pt", help="Idioma (ex.: pt). Use 'auto' para auto-detecção")
    ap.add_argument("--chunk-secs", type=int, default=60, help="Tamanho dos chunks (s) para progresso")
    ap.add_argument("--keywords", default="", help="Lista de palavras a procurar (separadas por vírgula)")
    ap.add_argument("--out", default="", help="Arquivo para salvar o JSON de DETECÇÕES (opcional)")
    # NOVO: controle do arquivo de transcrição
    ap.add_argument("--transcript-out", default="", help="Caminho do JSON da TRANSCRIÇÃO COMPLETA (padrão: <nome_do_áudio>.json)")
    ap.add_argument("--no-transcript", action="store_true", help="Não salvar a transcrição completa")
    ap.add_argument("--no-progress", action="store_true", help="Desativa as barras de progresso")
    args = ap.parse_args()

    if not os.path.exists(args.audio):
        print(json.dumps({"error": f"Audio not found: {args.audio}"}))
        sys.exit(1)

    explicit_keywords = [x.strip() for x in args.keywords.split(",")] if args.keywords else []

    segments, total_secs = transcribe_gpu_chunked(
        args.audio,
        model_name=args.model,
        language=(None if args.language.strip().lower() == "auto" else args.language.strip().lower()),
        chunk_secs=args.chunk_secs,
        progress=(not args.no_progress)
    )

    # (NOVO) Salvar transcrição completa
    if not args.no_transcript:
        base = os.path.splitext(os.path.basename(args.audio))[0]
        transcript_path = args.transcript_out or f"{base}.json"   # ex.: Aula02.json
        try:
            save_transcript_json(transcript_path, segments)
            log(f"💾 Transcrição completa salva em: {transcript_path}")
        except Exception as e:
            log(f"⚠️ Erro ao salvar transcrição completa em '{transcript_path}': {e}")

    # Detecções (stdout + --out opcional)
    detections = run_detection(segments, explicit_keywords, progress=(not args.no_progress))
    output = {
        "audio": os.path.abspath(args.audio),
        "segments_count": len(segments),
        "detections": detections
    }

    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(output, f, ensure_ascii=False, indent=2)
            log(f"💾 JSON de detecções salvo em: {args.out}")
        except Exception as e:
            log(f"⚠️ Erro ao salvar JSON de detecções em '{args.out}': {e}")

    # Sempre imprime as detecções no stdout
    print(json.dumps(output, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("\nInterrompido pelo usuário.")
        sys.exit(130)
