# -*- coding: utf-8 -*-
"""Padrao pedido pelo dono em 03/12: SEM esperar 15s entre marcacoes ("igual antigamente").

Depois de marcar, o robo vai direto para a proxima vaga e insiste; nao dorme e nao
faz varredura. A espera continua existindo so como opcao (MARK_COOLDOWN_SECONDS).
"""
import os
import sys

os.environ.pop("MARK_COOLDOWN_SECONDS", None)
os.environ.pop("MARK_COOLDOWN_RETRY_SECONDS", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bs4 import BeautifulSoup  # noqa: E402
import proeis_http as p  # noqa: E402

LOG = []
p._log = lambda tag, msg="": LOG.append(f"{tag}|{msg}")
p.emit_vaga = lambda *a, **k: None


class Relogio:
    def __init__(self):
        self.agora = 1000.0
        self.dormido = 0.0

    def monotonic(self):
        return self.agora

    def sleep(self, s):
        self.agora += max(0.0, s)
        self.dormido += max(0.0, s)


rel = Relogio()
p.time = rel
ok = True


def check(cond, msg):
    global ok
    print(("PASSOU  " if cond else "FALHOU  ") + msg)
    if not cond:
        ok = False


def tela(data, sucesso=False):
    linha = ("<tr><td>MOTO PATRULHA SÃO FIDÉLIS</td><td>13:00:00</td><td>8 h</td><td>AV X</td>"
             "<td>2 - curso: N</td><td><a href=\"javascript:__doPostBack('gv$ctl02$lnk','')\">Eu Vou</a></td></tr>")
    msg = "<span>Confirmacao no evento foi incluida com sucesso</span>" if sucesso else ""
    return BeautifulSoup(
        "<html><body><select id='ddlDataEvento' name='ddlDataEvento'>"
        f"<option value='1' selected>{data}</option></select>{msg}<table>{linha}</table></body></html>", "html.parser")


estado = {"data": "", "cliques": []}
c = p.ProeisHTTP(login="x", password="y", gemini_api_key="", debug=False)


def fill_filters(convenio, data, cpa, prefer=""):
    rel.agora += 0.4
    estado["data"] = data
    c.soup = tela(data)


def fill(soup, payload):
    c.last_captcha_conf = 1.0
    c._pending_captcha = {"image_b64": "aW1n", "answer": "ABC123", "model": "ocr-local"}


def post(payload):
    rel.agora += 0.3
    estado["cliques"].append(rel.agora)
    return tela(estado["data"], sucesso=True)      # site sem regra de intervalo


c.login_flow = lambda: setattr(rel, "agora", rel.agora + 0.3)
c.reset_navigation_state = lambda: None
c.navigate_to_service_page = lambda: None
c.fill_filters = fill_filters
c.form_payload = lambda soup: {}
c.fill_page_captcha = fill
c.set_reserva_checkbox = lambda soup, payload, on: None
c.post_form = post
c.audit_marking = lambda *a, **k: ""
c.verify_marking_in_menu = lambda *a, **k: False


def ev(data):
    return {"nome_evento": "MOTO PATRULHA SÃO FIDÉLIS", "convenio": "08 BPM - RAS", "cpa": "8o BPM - 6o CPA",
            "data_evento": data, "hora_evento": "13:00", "turno": "", "endereco": "", "disponivel": "nao-reserva"}


t0 = rel.agora
n = p.run_batch_events(client=c, events=[ev("2026-12-14"), ev("2026-12-15"), ev("2026-12-16")], dry_run=False,
                       scan_rounds=1, batch_window_seconds=60, batch_repeat_pause_seconds=1,
                       batch_max_no_action_rounds=0)
tempos = [round(t - t0, 1) for t in estado["cliques"]]
print("marcadas:", n, "| instantes dos cliques:", tempos, "| tempo dormindo:", rel.dormido)
check(n == 3, "as 3 vagas foram marcadas")
check(tempos[-1] < 5.0, f"as 3 sairam em sequencia, sem esperar 15s entre elas (ultima aos {tempos[-1]}s)")
check(rel.dormido == 0.0, "o robo nao dormiu nenhum segundo entre as marcacoes")
txt = "\n".join(LOG)
check("15s entre" not in txt and "[varredura]" not in txt, "sem espera e sem varredura no log")

print()
print("=== RESULTADO:", "TODOS OS TESTES PASSARAM ===" if ok else "HOUVE FALHA ===")
sys.exit(0 if ok else 1)
