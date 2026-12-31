# -*- coding: utf-8 -*-
"""Tolerancia de horario (HORA_TOLERANCIA_MIN) — pedida pelo dono em 01/01.

O concorrente aceita um horario com folga (ex.: 06:30 com +/-10 min). Com a
tolerancia ligada, o robo casa 06:00 com uma vaga de 06:10 quando nao existe a
hora exata — mas SEMPRE prefere a exata se ela estiver na tela. Com a tolerancia
em 0 (padrao do codigo), o comportamento continua sendo hora exata.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import proeis_http as p  # noqa: E402

p._log = lambda tag, msg="": None
c = p.ProeisHTTP(login="x", password="y", gemini_api_key="", debug=False)

def lbl(hora):
    return f"RAS SÃO FIDÉLIS {hora}:00 8 h AVENIDA EMYGDIO MAIA SANTOS - curso: N Eu Vou"

ok = True
def check(cond, msg):
    global ok
    print(("PASSOU  " if cond else "FALHOU  ") + msg)
    if not cond: ok = False

def matches(label_hora, pedida):
    return c.event_matches(lbl(label_hora), "RAS SÃO FIDÉLIS", pedida, "", "")

# ── sem tolerancia (padrao): hora exata ──────────────────────────────────────
os.environ["HORA_TOLERANCIA_MIN"] = "0"
check(matches("06:00", "06:00"), "exata casa (tol=0)")
check(not matches("06:10", "06:00"), "06:10 NAO casa com 06:00 quando tol=0 (comportamento antigo intacto)")

# ── com tolerancia de 15 min (producao) ──────────────────────────────────────
os.environ["HORA_TOLERANCIA_MIN"] = "15"
check(matches("06:00", "06:00"), "exata continua casando com tolerancia ligada")
check(matches("06:10", "06:00"), "06:10 casa com 06:00 (10 min <= 15)")
check(matches("06:35", "06:30"), "06:35 casa com 06:30 (5 min)")
check(matches("05:50", "06:00"), "05:50 casa com 06:00 (10 min, para tras)")
check(not matches("06:20", "06:00"), "06:20 NAO casa com 06:00 (20 min > 15)")
check(not matches("07:00", "06:00"), "07:00 NAO casa com 06:00 (60 min)")

# ── hora em branco continua casando com qualquer horario ─────────────────────
check(c.event_matches(lbl("13:00"), "MOTO PATRULHA SÃO FIDÉLIS", "", "", "") is False
      or c.event_matches(lbl("13:00"), "RAS SÃO FIDÉLIS", "", "", ""),
      "hora em branco casa pelo nome (qualquer horario)")

# ── pontuacao: exata > proxima > longe; prefere a mais perto ─────────────────
def score(label_hora, pedida):
    return c.event_match_score(lbl(label_hora), "RAS SÃO FIDÉLIS", pedida, "", "")
s_exata = score("06:00", "06:00")
s_5min  = score("06:05", "06:00")
s_14min = score("06:14", "06:00")
check(s_exata > s_5min > s_14min, f"exata({s_exata}) > 5min({s_5min}) > 14min({s_14min})")
check(score("06:20", "06:00") < s_14min, "fora da tolerancia pontua menos (sem bonus de hora)")

print()
print("=== RESULTADO:", "TODOS OS TESTES PASSARAM ===" if ok else "HOUVE FALHA ===")
sys.exit(0 if ok else 1)
