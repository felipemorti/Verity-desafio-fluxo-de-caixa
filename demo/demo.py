"""Demonstração ponta a ponta da solução, passo a passo, com verificação automática.

Uso (com o ambiente no ar):  docker compose run --rm demo
"""
import os
import sys
import time
import uuid

import requests

GATEWAY = os.environ.get("GATEWAY_URL", "http://localhost:8080").rstrip("/")
falhas = []


def verificar(descricao: str, condicao: bool, detalhe: str = ""):
    marca = "[OK]    " if condicao else "[FALHOU]"
    print(f"  {marca} {descricao}" + (f"  ({detalhe})" if detalhe else ""))
    if not condicao:
        falhas.append(descricao)


def titulo(texto: str):
    print(f"\n== {texto}")


def esperar_sistema(limite_s: int = 90):
    print("Aguardando o sistema ficar pronto...")
    inicio = time.time()
    while time.time() - inicio < limite_s:
        try:
            r = requests.post(f"{GATEWAY}/auth/token", timeout=3,
                              json={"client_id": "comerciante-001", "client_secret": "segredo-001"})
            if r.status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(2)
    print("O sistema não ficou pronto a tempo. Confira com: docker compose ps")
    sys.exit(2)


def obter_token(cliente: str, segredo: str) -> dict:
    r = requests.post(f"{GATEWAY}/auth/token", json={"client_id": cliente, "client_secret": segredo}, timeout=10)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def esperar_saldo(cab, dia, filial, esperado, limite_s=20):
    """O saldo é eventualmente consistente: aguarda até que o valor esperado apareça."""
    inicio = time.time()
    ultimo = None
    while time.time() - inicio < limite_s:
        r = requests.get(f"{GATEWAY}/v1/saldos/{dia}", params={"filial_id": filial}, headers=cab, timeout=10)
        ultimo = r.json()
        if r.status_code == 200 and ultimo["saldo_centavos"] == esperado:
            return True, time.time() - inicio, ultimo
        time.sleep(0.3)
    return False, time.time() - inicio, ultimo


def lancar(cab, tipo, valor, filial, chave):
    return requests.post(f"{GATEWAY}/v1/lancamentos", timeout=10, headers={**cab, "Idempotency-Key": chave},
                         json={"tipo": tipo, "valor_centavos": valor, "filial_id": filial, "descricao": f"demo {tipo}"})


def main():
    esperar_sistema()
    c1 = obter_token("comerciante-001", "segredo-001")
    c2 = obter_token("comerciante-002", "segredo-002")
    filial = f"demo-{uuid.uuid4().hex[:6]}"  # filial nova a cada execução: o saldo parte de zero
    print(f"Filial desta demonstração: {filial}")

    titulo("1. Segurança: sem token não entra")
    r = requests.get(f"{GATEWAY}/v1/lancamentos", timeout=10)
    verificar("Chamada sem token é recusada (401)", r.status_code == 401, f"status {r.status_code}")

    titulo("2. Registrar lançamentos")
    chaves = [uuid.uuid4().hex for _ in range(3)]
    credito1 = lancar(c1, "CREDITO", 10000, filial, chaves[0])
    credito2 = lancar(c1, "CREDITO", 5000, filial, chaves[1])
    debito = lancar(c1, "DEBITO", 3000, filial, chaves[2])
    verificar("Três lançamentos aceitos (201)", [credito1.status_code, credito2.status_code, debito.status_code] == [201, 201, 201])
    dia = credito1.json()["data_lancamento"]

    titulo("3. Idempotência: repetir a mesma chave não duplica")
    repetido = lancar(c1, "CREDITO", 5000, filial, chaves[1])
    verificar("Repetição devolve o mesmo lançamento (200)", repetido.status_code == 200
              and repetido.json()["id"] == credito2.json()["id"], f"status {repetido.status_code}")
    itens = requests.get(f"{GATEWAY}/v1/lancamentos", params={"data": dia, "filial_id": filial}, headers=c1, timeout=10).json()
    verificar("O extrato do dia tem exatamente 3 lançamentos", len(itens) == 3, f"{len(itens)} lançamentos")

    titulo("4. Saldo consolidado (atualizado por eventos, de forma assíncrona)")
    ok, tempo, saldo = esperar_saldo(c1, dia, filial, 12000)
    verificar("Saldo = 15000 - 3000 = 12000 centavos", ok, f"apareceu em {tempo:.1f}s; meta: até 5s")
    if saldo:
        verificar("Créditos 15000 e débitos 3000", saldo["total_creditos_centavos"] == 15000
                  and saldo["total_debitos_centavos"] == 3000)

    titulo("5. Estorno: corrige sem apagar o histórico")
    estorno = requests.post(f"{GATEWAY}/v1/lancamentos/{debito.json()['id']}/estorno", headers=c1, timeout=10)
    verificar("Estorno aceito (201) e de tipo oposto", estorno.status_code == 201 and estorno.json()["tipo"] == "CREDITO")
    ok, tempo, _ = esperar_saldo(c1, dia, filial, 15000)
    verificar("Saldo corrigido para 15000", ok, f"em {tempo:.1f}s")
    de_novo = requests.post(f"{GATEWAY}/v1/lancamentos/{debito.json()['id']}/estorno", headers=c1, timeout=10)
    verificar("Estornar de novo é recusado (409)", de_novo.status_code == 409, f"status {de_novo.status_code}")

    titulo("6. Isolamento: outro comerciante não vê estes dados")
    s2 = requests.get(f"{GATEWAY}/v1/saldos/{dia}", params={"filial_id": filial}, headers=c2, timeout=10).json()
    verificar("Saldo do outro comerciante é zero", s2["saldo_centavos"] == 0)
    l2 = requests.get(f"{GATEWAY}/v1/lancamentos/{credito1.json()['id']}", headers=c2, timeout=10)
    verificar("Lançamento de outro comerciante não é encontrado (404)", l2.status_code == 404, f"status {l2.status_code}")

    print("\n" + "=" * 60)
    if falhas:
        print(f"RESULTADO: {len(falhas)} verificação(ões) falharam:")
        for f in falhas:
            print(f"  - {f}")
        sys.exit(1)
    print("RESULTADO: todas as verificações passaram.")


if __name__ == "__main__":
    main()
