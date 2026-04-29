import argparse
import platform
import re
import subprocess
import sys
import time
from statistics import mean, median

# -------------------------
# Helpers
# -------------------------
def run(cmd, shell=False, timeout=60):
    """Run a command and return (rc, stdout)."""
    try:
        p = subprocess.run(
            cmd,
            shell=shell,
            timeout=timeout,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        out = (p.stdout or "") + (("\n" + p.stderr) if p.stderr else "")
        return p.returncode, out.strip()
    except subprocess.TimeoutExpired:
        return 124, f"[TIMEOUT] {cmd}"
    except Exception as e:
        return 1, f"[ERROR] {e}"

def hr(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)

def ps(cmd):
    """Run a PowerShell command (NoProfile)."""
    full = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd]
    return run(full)

def is_windows():
    return platform.system().lower() == "windows"

# -------------------------
# DNS / Network Tests
# -------------------------
def show_dns_servers():
    hr("1) DNS configurado no Windows (IPv4 / IPv6)")
    cmd = r"""
    $adapters = Get-DnsClientServerAddress |
      Where-Object { $_.ServerAddresses -and $_.InterfaceAlias -notmatch "Loopback" } |
      Select-Object InterfaceAlias, AddressFamily, ServerAddresses

    $adapters | Format-Table -AutoSize
    """
    rc, out = ps(cmd)
    print(out if out else "(sem saída)")
    return rc == 0

def flush_dns():
    hr("2) Limpando cache DNS (ipconfig /flushdns)")
    rc, out = run(["ipconfig", "/flushdns"])
    print(out if out else "(sem saída)")
    if rc != 0:
        print("Obs.: se falhar, tente rodar o Terminal como Administrador.")
    return rc == 0

def resolve_once(domain, server, rtype="A"):
    """Resolve one query using Resolve-DnsName. Returns (ok, elapsed_ms, output)."""
    # Use a single PowerShell call to reduce overhead.
    cmd = rf"""
    $sw = [System.Diagnostics.Stopwatch]::StartNew();
    try {{
      Resolve-DnsName -Name "{domain}" -Server "{server}" -Type {rtype} -DnsOnly -ErrorAction Stop | Out-Null
      $sw.Stop();
      "OK {rtype} {domain} via {server} ms=$($sw.Elapsed.TotalMilliseconds)"
    }} catch {{
      $sw.Stop();
      "FAIL {rtype} {domain} via {server} ms=$($sw.Elapsed.TotalMilliseconds) err=$($_.Exception.Message)"
    }}
    """
    rc, out = ps(cmd)
    ok = out.startswith("OK")
    ms_match = re.search(r"ms=([0-9.]+)", out)
    ms = float(ms_match.group(1)) if ms_match else None
    return ok, ms, out

def basic_dns_tests(domains, servers_v4, servers_v6):
    hr("3) Teste rápido de resolução (A e AAAA) por servidor")
    for domain in domains:
        print(f"\n--- Domínio: {domain} ---")
        # A (IPv4)
        for s in servers_v4:
            ok, ms, line = resolve_once(domain, s, "A")
            print(line)
        # AAAA (IPv6)
        for s in servers_v6:
            ok, ms, line = resolve_once(domain, s, "AAAA")
            print(line)

def stability_test(domain, server, rtype, samples):
    """Run multiple resolves and return stats."""
    times = []
    fails = 0
    for _ in range(samples):
        ok, ms, _ = resolve_once(domain, server, rtype)
        if ok and ms is not None:
            times.append(ms)
        else:
            fails += 1
    return {
        "server": server,
        "type": rtype,
        "samples": samples,
        "ok": len(times),
        "fail": fails,
        "avg_ms": mean(times) if times else None,
        "median_ms": median(times) if times else None,
        "min_ms": min(times) if times else None,
        "max_ms": max(times) if times else None,
    }

def show_stability(domain, servers_v4, servers_v6, samples):
    hr(f"4) Estabilidade ( {samples} consultas ) - domínio {domain}")
    results = []

    print("\nA (IPv4):")
    for s in servers_v4:
        r = stability_test(domain, s, "A", samples)
        results.append(r)
        print(f"- {s}: OK={r['ok']} FAIL={r['fail']} | avg={r['avg_ms']:.1f}ms med={r['median_ms']:.1f}ms"
              if r["avg_ms"] is not None else f"- {s}: OK={r['ok']} FAIL={r['fail']}")

    print("\nAAAA (IPv6):")
    for s in servers_v6:
        r = stability_test(domain, s, "AAAA", samples)
        results.append(r)
        print(f"- {s}: OK={r['ok']} FAIL={r['fail']} | avg={r['avg_ms']:.1f}ms med={r['median_ms']:.1f}ms"
              if r["avg_ms"] is not None else f"- {s}: OK={r['ok']} FAIL={r['fail']}")

    # Quick interpretation
    worst = sorted(results, key=lambda x: (x["fail"], (x["avg_ms"] or 10**9)), reverse=True)[0]
    if worst["fail"] > 0:
        print("\n⚠️  Houve falhas em pelo menos um teste. Isso sugere instabilidade (Wi-Fi/rota/VPN/firewall).")
    else:
        print("\n✅  Sem falhas nas amostras. DNS parece estável.")

def parse_ping_loss(text):
    """
    Try to extract packet loss percentage from Windows ping output (PT-BR or EN).
    Returns (loss_pct, sent, received, lost) or (None,...).
    """
    # PT-BR: Enviados = X, Recebidos = Y, Perdidos = Z (W% de perda)
    m = re.search(r"Enviados\s*=\s*(\d+),\s*Recebidos\s*=\s*(\d+),\s*Perdidos\s*=\s*(\d+)\s*\((\d+)%", text, re.I)
    if m:
        sent, recv, lost, pct = map(int, m.groups())
        return pct, sent, recv, lost

    # EN: Sent = X, Received = Y, Lost = Z (W% loss)
    m = re.search(r"Sent\s*=\s*(\d+),\s*Received\s*=\s*(\d+),\s*Lost\s*=\s*(\d+)\s*\((\d+)%", text, re.I)
    if m:
        sent, recv, lost, pct = map(int, m.groups())
        return pct, sent, recv, lost

    return None, None, None, None

def ping_test(host, count=20, ipv6=False):
    # Windows ping: -n count ; IPv6: -6
    cmd = ["ping", "-n", str(count)]
    if ipv6:
        cmd.insert(1, "-6")
    cmd.append(host)

    rc, out = run(cmd, timeout=60)
    loss_pct, sent, recv, lost = parse_ping_loss(out)
    return rc, out, loss_pct, sent, recv, lost

def show_ping(servers_v4, servers_v6):
    hr("5) Ping até os resolvedores (ajuda a separar DNS de Wi-Fi/rota)")
    # IPv4
    for s in servers_v4:
        print(f"\n--- ping IPv4 {s} ---")
        rc, out, loss, sent, recv, lost = ping_test(s, count=20, ipv6=False)
        if loss is not None:
            print(f"Perda: {loss}% (Enviados={sent} Recebidos={recv} Perdidos={lost})")
        else:
            print("(não consegui extrair a perda automaticamente; saída completa abaixo)")
        print(out)

    # IPv6
    for s in servers_v6:
        print(f"\n--- ping IPv6 {s} ---")
        rc, out, loss, sent, recv, lost = ping_test(s, count=20, ipv6=True)
        if loss is not None:
            print(f"Perda: {loss}% (Enviados={sent} Recebidos={recv} Perdidos={lost})")
        else:
            print("(não consegui extrair a perda automaticamente; saída completa abaixo)")
        print(out)

def ntp_stripchart(server="pool.ntp.br", samples=5):
    hr("6) Teste NTP (w32tm /stripchart)")
    cmd = ["w32tm", "/stripchart", f"/computer:{server}", "/dataonly", f"/samples:{samples}"]
    rc, out = run(cmd, timeout=60)
    print(out if out else "(sem saída)")
    if rc != 0:
        print("Obs.: se isso falhar mas DNS estiver ok, pode ser bloqueio de UDP 123 pela rede.")
    return rc == 0

# -------------------------
# Main
# -------------------------
def main():
    if not is_windows():
        print("Este script foi feito para Windows 11.")
        sys.exit(1)

    parser = argparse.ArgumentParser(description="Diagnóstico de DNS / rede (Windows 11)")
    parser.add_argument("--samples", type=int, default=50, help="Quantidade de consultas no teste de estabilidade (default: 50)")
    parser.add_argument("--domain", type=str, default="google.com", help="Domínio para o teste de estabilidade (default: google.com)")
    parser.add_argument("--no-flush", action="store_true", help="Não rodar ipconfig /flushdns")
    parser.add_argument("--also-google", action="store_true", help="Testar também Google DNS além do Cloudflare")
    args = parser.parse_args()

    # Cloudflare
    cf_v4 = ["1.1.1.1", "1.0.0.1"]
    cf_v6 = ["2606:4700:4700::1111", "2606:4700:4700::1001"]

    # Google (opcional)
    gg_v4 = ["8.8.8.8", "8.8.4.4"]
    gg_v6 = ["2001:4860:4860::8888", "2001:4860:4860::8844"]

    domains_quick = ["google.com", "cloudflare.com", "github.com", "pool.ntp.br"]

    show_dns_servers()

    if not args.no_flush:
        flush_dns()

    # Teste rápido Cloudflare (e Google se quiser)
    basic_dns_tests(domains_quick, cf_v4, cf_v6)
    if args.also_google:
        hr("3b) Teste rápido de resolução via Google DNS")
        basic_dns_tests(domains_quick, gg_v4, gg_v6)

    # Estabilidade
    show_stability(args.domain, cf_v4, cf_v6, args.samples)
    if args.also_google:
        hr(f"4b) Estabilidade via Google DNS - {args.domain}")
        show_stability(args.domain, gg_v4, gg_v6, args.samples)

    # Ping
    show_ping(cf_v4, cf_v6)

    # NTP check (já que seu caso envolvia isso)
    ntp_stripchart("pool.ntp.br", samples=5)

    hr("Fim")
    print("Se aparecer FAIL no teste de estabilidade ou perda no ping, o culpado costuma ser Wi-Fi/roteador/rota.\n"
          "Se tudo OK, DNS está bem configurado e estável.")

if __name__ == "__main__":
    main()
