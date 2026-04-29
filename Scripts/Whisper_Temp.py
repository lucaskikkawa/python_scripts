#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""
Script Python para:
1) Remover WhisperX e principais dependências de diarização;
2) Instalar/atualizar o Whisper "normal" (openai-whisper);
3) Tentar rodar na GPU (CUDA). Se não der, cai para CPU;
4) Transcrever: C:/Users/lucas/Music/Ajuste_Planilhas_MatMov.mp3
   Saída em:     C:/Users/lucas/Music/Transcricoes
Mostra status de cada etapa; o pip já exibe barras de progresso nos downloads.
Ao final, pede ENTER para sair.
"""

import os
import sys
import subprocess
from pathlib import Path

# Caminhos-alvo
AUDIO = r"C:\Users\lucas\Music\Ajuste_Planilhas_MatMov.mp3"
OUTDIR = r"C:\Users\lucas\Music\Transcricoes"

# Pacotes a remover (WhisperX e dependências comuns de diarização/alinhamento)
REMOVE_PACKAGES = [
    "whisperx",
    "pyannote.audio",
    "pyannote.core",
    "pyannote.pipeline",
    "speechbrain",
    "pytorch-lightning",
    "torchmetrics",
    "asteroid-filterbanks",
    "onnxruntime",
    "onnx",
    "librosa",
    "transformers",
    "torchaudio",
    "torchvision",
    "torch",  # removemos para reinstalar limpo depois (GPU/CPU)
]

def run(cmd, title=None, check=True):
    """Executa um comando, mostrando stdout/stderr em tempo real (com status)."""
    if title:
        print(f"\n=== {title} ===")
    if isinstance(cmd, str):
        print("> " + cmd)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, shell=True)
    else:
        print("> " + " ".join(cmd))
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, shell=False)
    for line in proc.stdout:
        print(line, end="")
    proc.wait()
    if check and proc.returncode != 0:
        raise RuntimeError(f"Comando falhou (exit {proc.returncode}).")
    return proc.returncode

def pip(*args, title=None, check=True):
    """Atalho para pip usando o Python atual (mostra progresso do pip)."""
    cmd = [sys.executable, "-m", "pip", *args]
    return run(cmd, title=title, check=check)

def ensure_paths():
    print(">>> Verificando caminhos...")
    if not Path(AUDIO).is_file():
        raise FileNotFoundError(f"Arquivo de áudio não encontrado:\n{AUDIO}")
    if not Path(OUTDIR).is_dir():
        print(f">>> Pasta de saída não encontrada. Criando: {OUTDIR}")
        Path(OUTDIR).mkdir(parents=True, exist_ok=True)

def remove_whisperx_env_traces():
    """Desinstala WhisperX e dependências relacionadas (se existirem)."""
    print(">>> Removendo WhisperX e dependências (se existirem)...")
    # pip desinstala o que existir; ignora o que não estiver instalado
    pip("uninstall", "-y", *REMOVE_PACKAGES, title="pip uninstall WhisperX & deps", check=False)

def install_whisper_and_torch():
    """
    Instala/atualiza PyTorch + torchaudio priorizando GPU (CUDA 11.8) — estável para GTX 1650,
    e depois instala o openai-whisper.
    """
    print("\n>>> Instalando/atualizando Whisper (openai-whisper) e PyTorch...")
    gpu_ok = True
    try:
        # GPU primeiro (CUDA 11.8) — boa compatibilidade com GTX 1650 no Windows
        pip("install", "--upgrade",
            "--index-url", "https://download.pytorch.org/whl/cu118",
            "torch==2.1.2+cu118", "torchaudio==2.1.2+cu118",
            title="pip install torch/torchaudio (CUDA 11.8)")
    except Exception as e:
        print(f"[AVISO] Falhou instalar PyTorch GPU (cu118): {e}")
        print(">>> Tentando PyTorch CPU...")
        gpu_ok = False
        pip("install", "--upgrade",
            "--index-url", "https://download.pytorch.org/whl/cpu",
            "torch==2.1.2+cpu", "torchaudio==2.1.2+cpu",
            title="pip install torch/torchaudio (CPU)")

    # Instalar/atualizar o Whisper normal
    pip("install", "-U", "openai-whisper", title="pip install openai-whisper")

    # ffmpeg (necessário) — se não tiver no PATH, tentar via winget no Windows
    print("\n>>> Verificando FFmpeg...")
    try:
        run("ffmpeg -version", title="ffmpeg -version", check=True)
    except Exception:
        if os.name == "nt":
            print("[INFO] FFmpeg não encontrado. Tentando instalar via winget...")
            try:
                run("winget install -e --id Gyan.FFmpeg", title="winget FFmpeg", check=False)
            except Exception:
                print("[AVISO] Não foi possível instalar o FFmpeg automaticamente. Instale manualmente se necessário.")
        else:
            print("[AVISO] FFmpeg não encontrado. Instale manualmente via seu gerenciador de pacotes.")

    return gpu_ok

def detect_gpu_available():
    """Imprime diagnóstico do Torch e retorna True/False para disponibilidade de CUDA."""
    print("\n>>> Testando disponibilidade da GPU no PyTorch...")
    code = (
        "import torch; "
        "print('torch', torch.__version__, 'cuda', getattr(torch.version,'cuda',None)); "
        "ok=torch.cuda.is_available(); print('CUDA available?', ok); "
        "print('GPU name:', torch.cuda.get_device_name(0) if ok else 'N/A')"
    )
    run([sys.executable, "-c", code], title="Teste CUDA (PyTorch)", check=False)

    try:
        import torch  # noqa: F401
        return bool(torch.cuda.is_available())
    except Exception:
        return False

def run_whisper(device_pref_gpu=True):
    """Executa whisper small/pt na GPU se possível; senão CPU."""
    use_gpu = False
    if device_pref_gpu:
        use_gpu = detect_gpu_available()

    device = "cuda" if use_gpu else "cpu"
    fp16 = "True" if use_gpu else "False"
    print(f"\n>>> Rodando Whisper em {'GPU (FP16)' if use_gpu else 'CPU'}...")

    cmd = [
        sys.executable, "-m", "whisper",
        AUDIO,
        "--model", "small",
        "--language", "pt",
        "--device", device,
        "--fp16", fp16,
        "--output_dir", OUTDIR,
    ]
    run(cmd, title="Transcrevendo com openai-whisper")

def main():
    print("==============================================")
    print(" WHISPER - Setup Limpo (GPU se possível)")
    print(" Áudio :", AUDIO)
    print(" Saída :", OUTDIR)
    print(" Python:", sys.executable)
    print("==============================================")

    ensure_paths()                      # checa/cria pasta Transcricoes
    remove_whisperx_env_traces()        # remove WhisperX e deps
    install_whisper_and_torch()         # instala torch (GPU se der) + openai-whisper
    run_whisper(device_pref_gpu=True)   # roda whisper small/pt na GPU; se não der, CPU

    input("\nPressione ENTER para sair...")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("\n[ERRO]", e)
        input("Pressione ENTER para sair...")
        sys.exit(1)

