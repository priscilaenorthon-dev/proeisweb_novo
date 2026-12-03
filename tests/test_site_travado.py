# -*- coding: utf-8 -*-
"""Reproduz a travada de 03/12 e prova que o robo nao fica mais parado nela.

Linha do tempo REAL (Brasilia), tirada do Cloud Logging:
  6h00:08  marcou MOTO PATRULHA 09/12
  6h00:23  o site para de responder (connect timeout / read timeout)
  6h01:15 -> 6h10:00  o robo so conseguiu trabalhar 4 eventos: cada um custava
           menu x4 (26s) + menu x4 de novo (26s) + "recuperacao de 60s" que na
           verdade durava ~145s (menu x4 + 3 logins x 4 tentativas)
  6h03:45  o site respondeu por ~15s — e o robo gastou esses segundos refazendo
           um login, em vez de usar a sessao que ja tinha
O que mudou:
  1. pausa entre tentativas 2s -> 0,5s;
  2. o menu nao e mais aberto 3x seguidas (login, limpeza, navegacao);
  3. site mudo = sondagem curta do menu, SEM refazer login e sem estourar a janela.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import requests  # noqa: E402
from bs4 import BeautifulSoup  # noqa: E402
import proeis_http as p  # noqa: E402

LOG = []
p._log = lambda tag, msg="": LOG.append(f"{tag}|{msg}")
p._phase = lambda *a, **k: None

ok = True


def check(cond, msg):
    global ok
    print(("PASSOU  " if cond else "FALHOU  ") + msg)
    if not cond:
        ok = False


class Relogio:
    def __init__(self):
        self.agora = 0.0

    def monotonic(self):
        return self.agora

    def sleep(self, s):
        self.agora += s


MENU = "<html><body><a id='btnEscala'>Escala</a></body></html>"
LOGIN = "<html><body><input id='txtSenha'/></body></html>"


class Resp:
    def __init__(self, html, url, status=200):
        self.text, self.url, self.status_code = html, url, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Server Error: Internal Server Error for url: {self.url}")


def novo_cliente(rel, volta_em, pagina=MENU, status=200, some_em=10 ** 9):
    """Cliente real com a rede trocada: mudo ate `volta_em`, depois responde."""
    c = p.ProeisHTTP(login="x", password="y", gemini_api_key="", debug=False)
    c.chamadas = []
    c.logins = 0

    class Sessao:
        cookies = type("C", (), {"clear": lambda self: None})()

        def request(self, method, url, timeout=None, **kw):
            c.chamadas.append((rel.agora, method, url.split("/")[-1]))
            if not (volta_em <= rel.agora < some_em):
                rel.agora += timeout[0]                 # connect timeout de verdade (5s)
                raise requests.ConnectTimeout("Connection to www.proeis.rj.gov.br timed out.")
            rel.agora += 0.3
            return Resp(pagina, url, status)

    c.session = Sessao()

    def login_flow():
        c.logins += 1
        rel.agora += 1.0
    c.login_flow = login_flow
    c.reset_session = lambda: None
    return c


# ─── 1. uma requisicao que falha custa menos tempo parado ────────────────────
rel = Relogio(); p.time = rel
c = novo_cliente(rel, volta_em=10 ** 9)
try:
    c.request("GET", p.MENU_URL)
except p.AutomationError:
    pass
print(f"requisicao sem resposta: {len(c.chamadas)} tentativas em {rel.agora:.1f}s (antes: 26s)")
check(len(c.chamadas) == 4, "continua insistindo 4x na mesma requisicao")
check(rel.agora <= 22, f"mas com 0,5s de pausa em vez de 2s ({rel.agora:.1f}s)")

rel = Relogio(); p.time = rel
c = novo_cliente(rel, volta_em=10 ** 9)
try:
    c.request("GET", p.MENU_URL, _attempts=1)
except p.AutomationError:
    pass
check(len(c.chamadas) == 1 and rel.agora <= 5.1, "a sondagem usa UMA tentativa (5s)")

# ─── 2. site mudo e depois volta: entra na hora, sem login a toa ─────────────
# 03/12: travou 6h00:23, respondeu 6h03:45 = 202s depois.
rel = Relogio(); p.time = rel
c = novo_cliente(rel, volta_em=202.0)
LOG.clear()
p.recover_until_ready(c, "Recuperacao apos falha recuperavel", 480)
print(f"site voltou em 202s -> robo de volta em {rel.agora:.1f}s, {c.logins} login(s), "
      f"{len(c.chamadas)} sondagens")
check(rel.agora - 202.0 <= 6, f"percebe a volta em ate ~6s ({rel.agora - 202.0:.1f}s depois)")
check(c.logins == 0, "sessao continua valida -> NAO refaz login (antes: 3 logins por ciclo)")
check(len(c.chamadas) >= 35, f"sondou sem parar ({len(c.chamadas)} sondagens; antes ~28 conexoes no mesmo tempo)")
txt = "\n".join(LOG)
check("[site-travado] PROEIS nao responde" in txt and "[site-travado] PROEIS voltou" in txt,
      "o log diz quando travou e quando voltou")
check(txt.count("[site-travado]") == 2, "sem encher o log (2 linhas, nao uma por sondagem)")

# ─── 3. voltou, mas a sessao caiu: ai sim, um login ──────────────────────────
rel = Relogio(); p.time = rel
c = novo_cliente(rel, volta_em=50.0, pagina=LOGIN)
p.recover_until_ready(c, "Recuperacao", 480)
check(c.logins == 1, "site volta pedindo senha -> faz exatamente 1 login")

# ─── 4. mudo a janela inteira: desiste NA janela (antes: 145s numa de 60s) ───
rel = Relogio(); p.time = rel
c = novo_cliente(rel, volta_em=10 ** 9)
erro = ""
try:
    p.recover_until_ready(c, "Recuperacao", 60)
except p.AutomationError as exc:
    erro = str(exc)
print(f"site mudo: recuperacao de 60s durou {rel.agora:.1f}s (em 03/12: ~145s)")
check(bool(erro), "site mudo a janela toda: devolve erro (nao trava para sempre)")
check(60 <= rel.agora <= 67, f"e respeita a janela de 60s ({rel.agora:.1f}s)")
check(c.logins == 0, "sem nenhum login contra site mudo")

# ─── 5. site responde com erro 500: caminho antigo (tenta login) ─────────────
rel = Relogio(); p.time = rel
c = novo_cliente(rel, volta_em=0.0, status=500)
p.recover_until_ready(c, "Recuperacao", 60)
check(c.logins == 1, "erro HTTP 500 no menu nao e 'site mudo': tenta o login como antes")
check(p.site_nao_respondeu(p.AutomationError("Falha de rede acessando x: Read timed out.")) is True
      and p.site_nao_respondeu(p.AutomationError("Falha de rede acessando x: 500 Server Error")) is False
      and p.site_nao_respondeu(p.AutomationError("Captcha recusado")) is False,
      "so timeout/queda de conexao contam como site mudo")

# ─── 6. o menu nao e mais aberto 3 vezes seguidas ────────────────────────────
rel = Relogio(); p.time = rel
c = novo_cliente(rel, volta_em=0.0)
c.request("GET", p.MENU_URL)                 # como o login termina: menu carregado
c.chamadas.clear()
c.reset_navigation_state()
check(len(c.chamadas) == 0, "apos o login, a limpeza de estado NAO pede o menu de novo")
c.postback = lambda *a, **k: BeautifulSoup("<html></html>", "html.parser")
c.has_service_fields = lambda soup: True
c._try_navigate_to_service_page()
check(len(c.chamadas) == 0, "e a navegacao reaproveita o mesmo menu (3 aberturas viraram 1)")

c.soup = None                                 # retry de evento: precisa de menu novo
c.reset_navigation_state()
c._try_navigate_to_service_page()
check(len([x for x in c.chamadas if x[1] == "GET"]) == 1,
      "num retry o menu e pedido UMA vez (antes: 2)")

# ─── 7. menu mudo na limpeza: sobe o erro na hora, nao repete 4 tentativas ───
rel = Relogio(); p.time = rel
c = novo_cliente(rel, volta_em=10 ** 9)
subiu = False
try:
    c.reset_navigation_state()
except p.AutomationError as exc:
    subiu = p.site_nao_respondeu(exc)
check(subiu, "menu mudo na limpeza de estado vira erro de rede imediato")
check(len(c.chamadas) == 4, f"sem repetir a mesma rodada na navegacao ({len(c.chamadas)} tentativas, antes 8)")

print()
print("=== RESULTADO:", "TODOS OS TESTES PASSARAM ===" if ok else "HOUVE FALHA ===")
sys.exit(0 if ok else 1)
