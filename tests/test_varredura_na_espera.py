# -*- coding: utf-8 -*-
"""Os 15s que o site exige entre inscricoes viram varredura das outras datas.

Pedido do dono em 03/12: enquanto espera o intervalo, o robo confere as datas
pendentes (so leitura) para o proximo clique ir a uma data que TEM vaga, em vez
de gastar a vez numa data vazia.
"""
import os
import sys

os.environ["BATCH_DEAD_ANCHOR_6H"] = "0"
os.environ["BATCH_DEAD_GRACE_SECONDS"] = "9999"   # nada de corte de data morta neste teste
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


POSTOS = {"2026-12-14": 2, "2026-12-16": 1, "2026-12-17": 3}   # 15/12 nao tem vaga


def tela(data, vaga, alerta=False, sucesso=False):
    linha = (f"<tr><td>MOTO PATRULHA SÃO FIDÉLIS</td><td>13:00:00</td><td>8 h</td>"
             f"<td>AVENIDA EMYDIO MAIA SANTOS</td><td>{POSTOS.get(data, 1)} - curso: N</td>"
             "<td><a href=\"javascript:__doPostBack('gv$ctl02$lnk','')\">Eu Vou</a></td></tr>") if vaga else ""
    outra = ("<tr><td>RAS CAMPOS 12H</td><td>07:00:00</td><td>12 h</td><td>RUA X</td><td>2 - curso: N</td>"
             "<td><a href=\"javascript:__doPostBack('gv$ctl03$lnk','')\">Eu Vou</a></td></tr>")
    script = ("<script>alert('Aguarde 15 segundos para realizar nova inscrição.');"
              "alert('Ação não permitida');</script>") if alerta else ""
    msg = "<span>Confirmacao no evento foi incluida com sucesso</span>" if sucesso else ""
    return BeautifulSoup(
        "<html><body><select id='ddlDataEvento' name='ddlDataEvento'>"
        f"<option value='1' selected>{data}</option></select>{msg}<table>{linha}{outra}</table>{script}</body></html>",
        "html.parser")


class Site:
    def __init__(self):
        self.ultima = None
        self.marcadas = []       # (data, instante)
        self.recusas = 0
        self.consultas = []      # (data, instante)
        self.data = ""


site = Site()
c = p.ProeisHTTP(login="x", password="y", gemini_api_key="", debug=False)


def tem_vaga(data):
    return data in POSTOS and data not in [d for d, _ in site.marcadas]


def fill_filters(convenio, data, cpa, prefer=""):
    rel.agora += 0.5
    site.data = data
    site.consultas.append((data, rel.agora))
    c.soup = tela(data, tem_vaga(data))


def fill(soup, payload):
    c.last_captcha_conf = 1.0
    c._pending_captcha = {"image_b64": "aW1n", "answer": "ABC123", "model": "ocr-local"}


def post(payload):
    rel.agora += 0.3
    if site.ultima is not None and rel.agora - site.ultima < 15.0:
        site.recusas += 1
        return tela(site.data, tem_vaga(site.data), alerta=True)
    site.ultima = rel.agora
    site.marcadas.append((site.data, rel.agora))
    return tela(site.data, False, sucesso=True)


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
    return {"nome_evento": "MOTO PATRULHA SÃO FIDÉLIS", "convenio": "08 BPM - RAS",
            "cpa": "8o BPM - 6o CPA", "data_evento": data, "hora_evento": "13:00",
            "turno": "", "endereco": "", "disponivel": "nao-reserva"}


DATAS = ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17"]
t0 = rel.agora
confirmadas = p.run_batch_events(
    client=c, events=[ev(d) for d in DATAS], dry_run=False, scan_rounds=1,
    batch_window_seconds=60, batch_repeat_pause_seconds=1, batch_max_no_action_rounds=0,
)
txt = "\n".join(LOG)
marc = [(d[5:], round(t - t0, 1)) for d, t in site.marcadas]
print("marcacoes (data, segundos):", marc, "| recusas:", site.recusas)

check(confirmadas == 3, f"as 3 vagas existentes foram marcadas ({confirmadas})")
check(site.recusas == 0, f"nenhum clique recusado ({site.recusas})")
check([d for d, _ in marc] == ["12-14", "12-16", "12-17"],
      "depois da 1a, o clique foi direto para 16/12 (pulou 15/12, que nao tem vaga)")
gaps = [b[1] - a[1] for a, b in zip(marc, marc[1:])]
check(all(15.0 <= g <= 18.5 for g in gaps),
      f"cada marcacao sai logo que os 15s vencem, mesmo varrendo no meio ({[round(g, 1) for g in gaps]}s)")
t1 = site.marcadas[0][1]
t2 = site.marcadas[1][1]
no_meio = sorted({d for d, t in site.consultas if t1 < t < t2 - 3.0})
check({"2026-12-15", "2026-12-16", "2026-12-17"} <= set(no_meio),
      f"durante a 1a espera o robo consultou as outras datas ({[d[5:] for d in no_meio]})")
check("[varredura]" in txt and "TEM VAGA (1 posto(s))" in txt and "sem vaga agora" in txt,
      "o log registra o que a varredura viu, com o numero de postos")
check("proximo clique vai para o evento 3/4" in txt, "o log explica por que pulou 15/12")

print()
print("=== RESULTADO:", "TODOS OS TESTES PASSARAM ===" if ok else "HOUVE FALHA ===")
sys.exit(0 if ok else 1)
