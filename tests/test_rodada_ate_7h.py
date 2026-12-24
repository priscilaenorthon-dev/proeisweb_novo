# -*- coding: utf-8 -*-
"""Rodada longa (5h58 -> 7h00): o robo nao pode encerrar cedo por falta de fila.

Pedido do dono em 16/12: ficar ate as 7h tentando. Sem `persist_until_deadline`
todas as datas eram cortadas como "sem plantao" ~6h03, as 3 re-admissoes se
gastavam em segundos e a rodada acabava ~6h05, com 55 minutos sobrando.

Cenario: 3 datas sem vaga; uma delas publica a vaga 40 minutos depois.
"""
import os
import sys

os.environ["BATCH_DEAD_GRACE_SECONDS"] = "0"
os.environ["BATCH_DEAD_ANCHOR_6H"] = "0"
os.environ["BATCH_DEAD_DROP_AFTER"] = "2"
os.environ["BATCH_DEAD_REVIVE_MAX"] = "3"
os.environ["BATCH_PERSIST_PAUSE_SECONDS"] = "5"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import proeis_http as p  # noqa: E402

ERRO_SEM_PLANTAO = ("Nao encontrei a linha exata do evento solicitado. Nenhuma vaga desse "
                    "evento nessa data (esgotada ou nao publicada); o cadastro pode estar certo.")
JANELA = 3720.0
VAGA_APARECE_EM = 2400.0      # 40 min depois do inicio (~6h38)


class Relogio:
    def __init__(self):
        self.agora = 0.0

    def monotonic(self):
        return self.agora

    def sleep(self, s):
        self.agora += s


def rodar(persistir):
    rel = Relogio()
    p.time = rel
    chamadas = {"A": 0, "B": 0, "C": 0}
    marcou_em = []

    def fake_run_one(client, event, index, total, dry_run, scan_rounds,
                     recovery_window_seconds, last_group, known_alive=False):
        rel.agora += 1.5                      # custo real de abrir e filtrar uma data
        nome = event["nome_evento"]
        chamadas[nome] += 1
        if nome == "B" and rel.agora >= VAGA_APARECE_EM:
            marcou_em.append(rel.agora)
            return True, True, ("", "", ""), ""
        return True, False, ("", "", ""), ERRO_SEM_PLANTAO

    p.run_one_batch_event = fake_run_one
    log = []
    p._log = lambda tag, msg="": log.append(f"{tag}|{msg}")

    def ev(nome, data):
        return {"nome_evento": nome, "convenio": "08 BPM - RAS", "cpa": "8o BPM - 6o CPA",
                "data_evento": data, "hora_evento": "", "turno": "", "endereco": "",
                "disponivel": "nao-reserva"}

    class FakeClient:
        seen_vaga_labels = []

    conf = p.run_batch_events(
        client=FakeClient(),
        events=[ev("A", "2026-12-24"), ev("B", "2026-12-25"), ev("C", "2026-12-26")],
        dry_run=False, scan_rounds=1, batch_window_seconds=int(JANELA),
        batch_repeat_pause_seconds=1, batch_max_no_action_rounds=0,
        persist_until_deadline=persistir,
    )
    return conf, rel.agora, chamadas, marcou_em, "\n".join(log)


ok = True


def check(cond, msg):
    global ok
    print(("PASSOU  " if cond else "FALHOU  ") + msg)
    if not cond:
        ok = False


conf0, fim0, ch0, _, _ = rodar(False)
print(f"SEM persistir: encerrou em {fim0:.0f}s de {JANELA:.0f}s, confirmadas={conf0}, chamadas={ch0}")
check(fim0 < 300 and conf0 == 0,
      f"jeito antigo reproduzido: desiste em {fim0:.0f}s e perde a vaga das 6h38")

conf1, fim1, ch1, marcou, txt = rodar(True)
print(f"COM persistir: encerrou em {fim1:.0f}s, confirmadas={conf1}, chamadas={ch1}")
check(conf1 == 1, "a vaga publicada 40 minutos depois FOI marcada")
check(marcou and marcou[0] - VAGA_APARECE_EM <= 30,
      f"em ate 30s depois de aparecer ({(marcou[0] - VAGA_APARECE_EM) if marcou else -1:.0f}s)")
check(fim1 >= JANELA - 70, f"as outras datas seguiram sendo tentadas ate o fim da janela ({fim1:.0f}s)")
check(fim1 <= JANELA + 15, f"sem passar da janela ({fim1:.0f}s <= {JANELA:.0f}s)")
voltas = txt.count("Re-admitindo")
check(voltas > 3, f"as datas cortadas voltam sempre, nao so 3 vezes ({voltas} voltas)")
por_min = sum(ch1.values()) / (fim1 / 60)
check(por_min <= 30, f"ritmo contido: {por_min:.0f} consultas/minuto (pausa de 5s entre as voltas)")

# ─── 17/12: fila ocupada nao pode impedir a volta das datas cortadas ─────────
# D fica a hora inteira "com vaga vista" (nunca e cortada, como 23/12 naquele dia);
# E e cortada cedo e publica a vaga aos 30 minutos.
def rodar_fila_ocupada():
    rel = Relogio()
    p.time = rel
    chamadas = {"D": 0, "E": 0}
    marcou = []

    def fake(client, event, index, total, dry_run, scan_rounds,
             recovery_window_seconds, last_group, known_alive=False):
        rel.agora += 1.5
        nome = event["nome_evento"]
        chamadas[nome] += 1
        if nome == "D":
            return True, False, ("", "", ""), "Clique executado, mas o site nao confirmou a marcacao."
        if rel.agora >= 1800:
            marcou.append(rel.agora)
            return True, True, ("", "", ""), ""
        return True, False, ("", "", ""), ERRO_SEM_PLANTAO

    p.run_one_batch_event = fake
    log = []
    p._log = lambda tag, msg="": log.append(f"{tag}|{msg}")

    class C:
        seen_vaga_labels = []

    def ev(nome, data):
        return {"nome_evento": nome, "convenio": "08 BPM - RAS", "cpa": "8o BPM - 6o CPA",
                "data_evento": data, "hora_evento": "", "turno": "", "endereco": "",
                "disponivel": "nao-reserva"}
    conf = p.run_batch_events(
        client=C(), events=[ev("D", "2026-12-23"), ev("E", "2026-12-26")],
        dry_run=False, scan_rounds=1, batch_window_seconds=int(JANELA),
        batch_repeat_pause_seconds=1, batch_max_no_action_rounds=0,
        persist_until_deadline=True,
    )
    return conf, chamadas, marcou, "\n".join(log)


conf2, ch2, marcou2, txt2 = rodar_fila_ocupada()
print(f"FILA OCUPADA: confirmadas={conf2}, chamadas={ch2}")
check("descartado da fila" in txt2, "E foi cortada cedo (cenario de 17/12 reproduzido)")
check(conf2 == 1 and marcou2, "E voltou para a fila mesmo com D ocupando a rodada, e foi marcada")
check(marcou2 and marcou2[0] - 1800 <= 100,
      f"em ate ~90s depois de a vaga aparecer ({(marcou2[0] - 1800) if marcou2 else -1:.0f}s)")
check(ch2["E"] >= 30, f"E foi consultada a hora inteira ({ch2['E']} vezes; em 17/12 foram 7)")

print()
print("=== RESULTADO:", "TODOS OS TESTES PASSARAM ===" if ok else "HOUVE FALHA ===")
sys.exit(0 if ok else 1)
