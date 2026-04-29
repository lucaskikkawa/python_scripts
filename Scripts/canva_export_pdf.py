# canva_export_pdf.py
import argparse, asyncio, time, sys
from pathlib import Path
import img2pdf
from PIL import Image
from playwright.async_api import async_playwright

# ---------- Aparência/UX ----------
USE_TTY = sys.stdout.isatty()

def _bar(i, total, width=28):
    if total <= 0: total = 1
    frac = max(0.0, min(1.0, i/total))
    filled = int(frac * width)
    return "█"*filled + "░"*(width - filled)

def log(msg):
    print(msg, flush=True)

def log_step(msg):
    print(f"• {msg}", flush=True)

def log_progress(i, total, phase):
    if USE_TTY:
        print(f"\r[{_bar(i, total)}] {i}/{total} {phase:}", end="", flush=True)
    else:
        # ambientes sem TTY (logs CI, redirecionado) — imprime linha normal
        print(f"[{i}/{total}] {phase}", flush=True)

def log_progress_done():
    if USE_TTY:
        print()  # quebra a linha da barra
# ----------------------------------

CSS_HIDE_UI = """
header, nav, footer, [data-testid="top-bar"], [data-testid="bottom-bar"],
[aria-label="Controles"], [data-testid*="controls"], [data-testid*="toolbar"],
[role="dialog"], [role="navigation"] {
  display:none !important; opacity:0 !important; visibility:hidden !important;
}
body { background:#ffffff !important; }
"""

CSS_KILL_MOTION = """
* {
  animation: none !important;
  animation-delay: 0s !important;
  animation-duration: 0s !important;
  transition: none !important;
  scroll-behavior: auto !important;
}
"""

PAUSE_MEDIA_JS = """
(() => {
  document.querySelectorAll('video').forEach(v => { try { v.pause(); } catch(e){} });
  document.querySelectorAll('canvas').forEach(c => { c.style.animation='none'; c.style.transition='none'; });
})();
"""

WAIT_READY_JS = """
() => {
  const imgs = Array.from(document.images || []);
  const allImgsDone = imgs.every(i => i.complete && i.naturalWidth > 0);
  const fontsLoaded = (document.fonts && document.fonts.status === 'loaded');
  return allImgsDone && fontsLoaded;
}
"""

async def run(url: str, slides: int, out_pdf: str, width: int, height: int, scale: float, delay_ms: int, reduce_motion: bool):
    t0 = time.perf_counter()
    base = url.split("#")[0]
    frames_dir = Path("frames")
    frames_dir.mkdir(exist_ok=True)

    log_step("Iniciando Chromium…")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": width, "height": height},
            device_scale_factor=scale,
        )
        page = await context.new_page()

        if reduce_motion:
            await page.emulate_media(reduced_motion="reduce")

        images = []
        log_step(f"Exportando {slides} slide(s)…")
        for i in range(1, slides + 1):
            t_slide = time.perf_counter()
            target = f"{base}#{i}"
            log_progress(i-1, slides, f"carregando slide {i}…")
            await page.goto(target, wait_until="networkidle")

            # Hide UI / kill motion
            await page.add_style_tag(content=CSS_HIDE_UI)
            if reduce_motion:
                await page.add_style_tag(content=CSS_KILL_MOTION)

            # Aguarda fonts + images
            try:
                await page.wait_for_function("document.fonts && document.fonts.ready.then(()=>true)", timeout=5000)
            except:
                pass
            try:
                await page.wait_for_function(WAIT_READY_JS, timeout=7000)
            except:
                pass

            await page.evaluate(PAUSE_MEDIA_JS)

            if delay_ms > 0:
                await page.wait_for_timeout(delay_ms)

            img_path = frames_dir / f"{i:03}.png"
            log_progress(i, slides, f"capturando slide {i}…")
            await page.screenshot(path=str(img_path), full_page=True)
            images.append(img_path)
            dt = time.perf_counter() - t_slide
            log_progress(i, slides, f"capturado ( {dt:.1f}s )")

        log_progress_done()
        await context.close()
        await browser.close()

    log_step("Gerando PDF (A4 paisagem)…")
    a4_landscape = (img2pdf.mm_to_pt(297), img2pdf.mm_to_pt(210))
    layout_fun = img2pdf.get_layout_fun(a4_landscape)

    with open(out_pdf, "wb") as f:
        f.write(img2pdf.convert([str(p) for p in images], layout_fun=layout_fun))

    total_time = time.perf_counter() - t0
    log_step(f"PDF gerado: {out_pdf}  ({len(images)} página(s))")
    log_step(f"Tempo total: {total_time:.1f}s  |  médio por slide: {total_time/max(1,slides):.1f}s")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Exportar apresentação do Canva (viewer) para PDF com barra de progresso")
    ap.add_argument("--url", required=True, help="Link de visualização do Canva (termina com #1)")
    ap.add_argument("--slides", type=int, required=True, help="Total de slides (ex.: 31)")
    ap.add_argument("--out", default="apresentacao.pdf", help="Nome do PDF de saída")
    ap.add_argument("--width", type=int, default=1920, help="Largura do viewport")
    ap.add_argument("--height", type=int, default=1080, help="Altura do viewport")
    ap.add_argument("--scale", type=float, default=2.0, help="Device scale factor (qualidade)")
    ap.add_argument("--delay", type=int, default=2000, help="Delay em ms antes do screenshot")
    ap.add_argument("--reduce-motion", action="store_true", help="Força reduzir movimento/animações")
    args = ap.parse_args()
    asyncio.run(run(args.url, args.slides, args.out, args.width, args.height, args.scale, args.delay, args.reduce_motion))
