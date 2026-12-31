# -*- coding: utf-8 -*-
"""Virada das 6h: reinicia a fila na ordem cadastrada (pedido do dono 01/01).

Em 31/12 o robo comecou as 5h58 e, quando o relogio cruzou 6h00, a fila ja
estava no evento 12 — por isso 04-06/01 so foram tentadas as 6h02. Agora, no
primeiro instante apos as 6h00, a fila volta para a ordem cadastrada (evento 1
primeiro), para o 1o clique das 6h ir ao 1o evento.
"""
import os
import sys
import datetime as _dt

os.environ["BATCH_DEAD_ANCHOR_6H"] = "0"
os.environ["HORA_TOLERANCIA_MIN"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import proeis_http as p  # noqa: E402

p._log = lambda tag, msg="": LOG.append(msg)
LOG = []
ERRO_TELA_VAZIA = f"Nao encontrei a linha exata do evento solicitado. {p.PAGINA_VAZIA_MARCA}"

ok = True
def check(cond, msg):
    global ok
    print(("PASSOU  " if cond else "FALHOU  ") + msg)
    if not cond: ok = False


class FakeDT:
    """now() devolve 05:59 (Brasilia) nas primeiras chamadas e 06:00 depois."""
    chamadas = 0
    flip_em = 4
    @classmethod
    def now(cls):
        cls.chamadas += 1
        # Brasilia = UTC-3; o codigo faz now()-3h. 08:59 UTC -> 05:59 BR.
        if cls.chamadas <= cls.flip_em:
            return _dt.datetime(2027, 1, 7, 8, 59, 0)
        return _dt.datetime(2027, 1, 7, 9, 0, 1)


ORDEM = []
def fake_run_one(client, event, index, total, dry_run, scan_rounds,
                 recovery_window_seconds, last_group, known_alive=False):
    ORDEM.append(index)
    return True, False, ("", "", ""), ERRO_TELA_VAZIA


def ev(nome, data):
    return {"nome_evento": nome, "convenio": "08 BPM - RAS", "cpa": "8o BPM - 6o CPA",
            "data_evento": data, "hora_evento": "", "turno": "", "endereco": "",
            "disponivel": "nao-reserva"}


class FakeClient:
    seen_vaga_labels = []


# janela 0 => uma rodada so (deadline None).
p.run_one_batch_event = fake_run_one
p.datetime = FakeDT  # patch so do datetime dentro do run_batch_events
try:
    p.run_batch_events(
        client=FakeClient(),
        events=[ev("RAS", "2027-01-04"), ev("RAS", "2027-01-05"), ev("RAS", "2027-01-06")],
        dry_run=False, scan_rounds=1, batch_window_seconds=0,
        batch_repeat_pause_seconds=0, batch_max_no_action_rounds=0,
    )
finally:
    p.datetime = _dt.datetime

txt = "\n".join(LOG)
print("ordem de processamento:", ORDEM)
check("reiniciando a fila na ordem cadastrada" in txt, "a virada das 6h disparou o reinicio da fila")
# Evento 1 foi tentado antes das 6h (fila original) e, apos a virada, a fila
# voltou para [1,2,3]: o evento 1 e tentado de novo na frente.
check(ORDEM[:1] == [1], "antes da virada comeca no evento 1")
check(ORDEM.count(1) >= 2, "apos a virada o evento 1 volta para a frente da fila")
check(ORDEM[-3:] == [1, 2, 3], f"apos a virada a fila segue a ordem cadastrada 1,2,3 (foi {ORDEM[-3:]})")

# Com a virada desligada, nao reordena.
LOG.clear(); ORDEM.clear(); FakeDT.chamadas = 0
os.environ["BATCH_RESCAN_6H"] = "0"
p.run_one_batch_event = fake_run_one
p.datetime = FakeDT
try:
    p.run_batch_events(
        client=FakeClient(),
        events=[ev("RAS", "2027-01-04"), ev("RAS", "2027-01-05"), ev("RAS", "2027-01-06")],
        dry_run=False, scan_rounds=1, batch_window_seconds=0,
        batch_repeat_pause_seconds=0, batch_max_no_action_rounds=0,
    )
finally:
    p.datetime = _dt.datetime
    os.environ.pop("BATCH_RESCAN_6H", None)
check("reiniciando a fila" not in "\n".join(LOG) and ORDEM == [1, 2, 3],
      "BATCH_RESCAN_6H=0 desliga a virada (fila normal 1,2,3)")

print()
print("=== RESULTADO:", "TODOS OS TESTES PASSARAM ===" if ok else "HOUVE FALHA ===")
sys.exit(0 if ok else 1)
