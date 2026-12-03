# -*- coding: utf-8 -*-
"""Reproduz a regra que o site passou a anunciar em 03/12 e prova que o robo a respeita.

Mensagem do site: "Aguarde 15 segundos para realizar nova inscricao." Naquela quinta
o robo marcou 09/12 as 6h00:08 e gastou 5 cliques recusados em 7s nas vagas de 10/12
e 11/12 (relogar nao adiantou). Na rodada manual das 7h18 foram 10 recusas em 12s e a
segunda vaga so entrou 25s depois da primeira.
"""
import os
import sys

# A espera e opcional (padrao desligado desde 03/12); aqui ela e ligada para o teste.
os.environ["MARK_COOLDOWN_SECONDS"] = "15.5"
os.environ["MARK_COOLDOWN_RETRY_SECONDS"] = "3"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bs4 import BeautifulSoup  # noqa: E402
import proeis_http as p  # noqa: E402

LOG = []
p._log = lambda tag, msg="": LOG.append(f"{tag}|{msg}")
p.emit_vaga = lambda *a, **k: None


class Relogio:
    def __init__(self):
        self.agora = 1000.0

    def monotonic(self):
        return self.agora

    def sleep(self, s):
        self.agora += max(0.0, s)


rel = Relogio()
p.time = rel

ok = True


def check(cond, msg):
    global ok
    print(("PASSOU  " if cond else "FALHOU  ") + msg)
    if not cond:
        ok = False


def tela(data, alerta=False, sucesso=False):
    linha = ("<tr><td>MOTO PATRULHA SÃO FIDÉLIS</td><td>13:00:00</td><td>8 h</td>"
             "<td>AVENIDA EMYDIO MAIA SANTOS</td><td>2 - curso: N</td>"
             "<td><a href=\"javascript:__doPostBack('gv$ctl02$lnk','')\">Eu Vou</a></td></tr>")
    script = ("<script>alert('Aguarde 15 segundos para realizar nova inscrição.');"
              "alert('Ação não permitida');</script>") if alerta else ""
    msg = "<span>Confirmacao no evento foi incluida com sucesso</span>" if sucesso else ""
    return BeautifulSoup(
        "<html><body><select id='ddlDataEvento' name='ddlDataEvento'>"
        f"<option value='1' selected>{data}</option></select>{msg}<table>{linha}</table>{script}</body></html>",
        "html.parser")


class Site:
    """So aceita inscricao 15s depois da anterior (por conta, nao por sessao)."""
    def __init__(self, ultima=None):
        self.ultima = ultima
        self.aceitas = []
        self.recusas = 0
        self.data = ""


def novo_cliente(site):
    c = p.ProeisHTTP(login="x", password="y", gemini_api_key="", debug=False)

    def fill_filters(convenio, data, cpa, prefer=""):
        rel.agora += 0.4          # filtrar leva um tempo
        site.data = data
        c.soup = tela(data)

    def fill(soup, payload):
        c.last_captcha_conf = 1.0
        c._pending_captcha = {"image_b64": "aW1n", "answer": "ABC123", "model": "ocr-local"}

    def post(payload):
        rel.agora += 0.3
        if site.ultima is not None and rel.agora - site.ultima < 15.0:
            site.recusas += 1
            return tela(site.data, alerta=True)
        site.ultima = rel.agora
        site.aceitas.append(rel.agora)
        return tela(site.data, sucesso=True)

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
    return c


def ev(data):
    return {"nome_evento": "MOTO PATRULHA SÃO FIDÉLIS", "convenio": "08 BPM - RAS",
            "cpa": "8o BPM - 6o CPA", "data_evento": data, "hora_evento": "13:00",
            "turno": "", "endereco": "", "disponivel": "nao-reserva"}


# ─── 1. tres vagas seguidas: espera os 15s e nao leva recusa ────────────────
site = Site()
c = novo_cliente(site)
t0 = rel.agora
grupo = ("", "", "")
marcadas = 0
for i, d in enumerate(["2026-12-09", "2026-12-10", "2026-12-11"], 1):
    _ok, sucesso, grupo, erro = p.run_one_batch_event(c, ev(d), i, 3, False, 1, 0, grupo)
    marcadas += 1 if sucesso else 0
tempos = [round(t - t0, 1) for t in site.aceitas]
print(f"marcadas={marcadas} recusas={site.recusas} | instantes das marcacoes: {tempos}s")
check(marcadas == 3, "as 3 vagas foram marcadas")
check(site.recusas == 0, f"NENHUM clique recusado (em 03/12 foram 5 em 7s; agora {site.recusas})")
gaps = [b - a for a, b in zip(site.aceitas, site.aceitas[1:])]
check(all(15.0 <= g <= 17.5 for g in gaps),
      f"cada marcacao sai logo que os 15s vencem (intervalos: {[round(g, 1) for g in gaps]}s)")
check(any("15s entre" in l for l in LOG), "o log explica a espera")

# ─── 2. intervalo ja em curso sem o robo saber (marcacao feita por fora) ────
LOG.clear()
site = Site(ultima=rel.agora - 4.0)      # alguem marcou 4s atras
c = novo_cliente(site)
_ok, sucesso, grupo, erro = p.run_one_batch_event(c, ev("2026-12-12"), 1, 1, False, 1, 0, ("", "", ""))
print(f"intervalo desconhecido: sucesso={sucesso} recusas={site.recusas}")
check(sucesso is False and 1 <= site.recusas <= 3,
      f"sem saber do intervalo, tenta poucas vezes nesta passada ({site.recusas} recusas), espacadas")
check(any("aguardar entre inscricoes" in l for l in LOG), "reconhece a mensagem 'Aguarde 15 segundos'")
_ok, sucesso, grupo, erro = p.run_one_batch_event(c, ev("2026-12-12"), 1, 1, False, 1, 0, ("", "", ""))
_ok2, sucesso2 = _ok, sucesso
if not sucesso:
    _ok2, sucesso2, grupo, erro = p.run_one_batch_event(c, ev("2026-12-12"), 1, 1, False, 1, 0, ("", "", ""))
check(sucesso or sucesso2, "nas passadas seguintes a vaga entra, assim que o intervalo do site vence")
check(site.recusas <= 8, f"total de recusas contido ({site.recusas}); em 03/12 as 7h18 foram 10 em 12s")

print()
print("=== RESULTADO:", "TODOS OS TESTES PASSARAM ===" if ok else "HOUVE FALHA ===")
sys.exit(0 if ok else 1)
