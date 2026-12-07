"""Teste de carga do consolidado: valida o requisito de 50 requisições por segundo com até 5% de perda.

Uso:  docker compose run --rm demo python teste_carga.py --rps 50 --segundos 20
"""
import argparse
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import requests
from requests.adapters import HTTPAdapter


def percentil(ordenados, p):
    if not ordenados:
        return 0.0
    return ordenados[min(len(ordenados) - 1, int(len(ordenados) * p))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=os.environ.get("GATEWAY_URL", "http://localhost:8080"))
    ap.add_argument("--rps", type=int, default=50, help="requisições por segundo")
    ap.add_argument("--segundos", type=int, default=20)
    args = ap.parse_args()
    url = args.url.rstrip("/")

    r = requests.post(f"{url}/auth/token", json={"client_id": "comerciante-001", "client_secret": "segredo-001"}, timeout=10)
    r.raise_for_status()
    cab = {"Authorization": f"Bearer {r.json()['access_token']}"}

    sessao = requests.Session()
    adaptador = HTTPAdapter(pool_connections=100, pool_maxsize=100)
    sessao.mount("http://", adaptador)
    alvo = f"{url}/v1/saldos/{date.today().isoformat()}?filial_id=matriz"
    resultados = []

    def chamada():
        inicio = time.perf_counter()
        try:
            resposta = sessao.get(alvo, headers=cab, timeout=5)
            ok = resposta.status_code == 200
        except requests.RequestException:
            ok = False
        resultados.append((ok, time.perf_counter() - inicio))

    total = args.rps * args.segundos
    print(f"Enviando {args.rps} requisições por segundo durante {args.segundos}s ({total} no total)...")
    with ThreadPoolExecutor(max_workers=100) as pool:
        inicio = time.perf_counter()
        for i in range(total):
            espera = inicio + i / args.rps - time.perf_counter()
            if espera > 0:
                time.sleep(espera)
            pool.submit(chamada)
    duracao = time.perf_counter() - inicio

    falhas = sum(1 for ok, _ in resultados if not ok)
    perda = 100.0 * falhas / max(len(resultados), 1)
    tempos = sorted(t for _, t in resultados)
    p50, p95, p99 = (percentil(tempos, p) * 1000 for p in (0.50, 0.95, 0.99))

    print(f"\nRequisições: {len(resultados)} em {duracao:.1f}s  ({len(resultados) / duracao:.1f} por segundo)")
    print(f"Falhas: {falhas}  ->  perda de {perda:.2f}%   (meta do enunciado: no máximo 5%)")
    print(f"Latência: p50 {p50:.0f} ms | p95 {p95:.0f} ms | p99 {p99:.0f} ms   (meta de projeto: p95 abaixo de 200 ms)")
    print("RESULTADO:", "ATENDE ao requisito de perda" if perda <= 5 else "NÃO ATENDE ao requisito de perda")
    raise SystemExit(0 if perda <= 5 else 1)


if __name__ == "__main__":
    main()
