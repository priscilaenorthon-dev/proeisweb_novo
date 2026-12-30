# -*- coding: utf-8 -*-
"""Cancelamento de inscricao (tela Cancelar do app).

Fluxo mapeado no site real em 30/12, quando um teste marcou por engano uma
RESERVA para o mesmo dia e o dono pediu para apagar pelo sistema:
  menu -> Escala -> filtra convenio+data -> filtra evento -> grade ->
  Delete$N -> tela de confirmacao -> justificativa + btnExcluir -> alert de sucesso.
A regra de ouro: so apaga se for EXATAMENTE a inscricao pedida.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bs4 import BeautifulSoup  # noqa: E402
import proeis_http as p  # noqa: E402

p._log = lambda tag, msg="": None
ok = True


def check(cond, msg):
    global ok
    print(("PASSOU  " if cond else "FALHOU  ") + msg)
    if not cond:
        ok = False


def html(corpo):
    return BeautifulSoup(f"<html><body><form>{corpo}</form></body></html>", "html.parser")


MENU = "<a id='btnEscala' href=\"javascript:__doPostBack('btnEscala','')\">Escala</a>"
FILTRO = ("<select name='ddlConvenio'><option value='0'>Selecione</option><option value='54'>08 BPM - RAS</option></select>"
          "<input name='txtDtEvento' type='text' value=''/>"
          "<select name='ddlEvento'><option value='0'>Selecione</option>{ev}</select>"
          "<input type='submit' name='btnConsultar' id='btnConsultar' value='Filtrar'/>{grade}")
EVS = "<option value='419439'>MOTO PATRULHA SÃO FIDÉLIS</option><option value='7'>RAS SÃO FIDÉLIS</option>"


def linha(i, evento, dt, tipo="RESERVA"):
    return (f"<tr><td>{evento}</td><td>{dt}</td><td>AUGUSTO/ CABO PM</td><td>109792</td><td>{tipo}</td>"
            f"<td><a href=\"javascript:__doPostBack('grdInscricoes','Select${i}')\"></a></td>"
            f"<td><a href=\"javascript:__doPostBack('grdInscricoes','Delete${i}')\"></a></td></tr>")


def detalhes(evento, dt):
    return (f"<input name='txtNmConvenio' value='08 BPM - RAS'/><input name='txtNmEvento' value='{evento}'/>"
            f"<input name='txtDtEvento' value='{dt}'/><textarea name='txtJustificativa'></textarea>"
            f"<input type='image' name='btnExcluir' id='btnExcluir'/>")


class Site:
    """Simula o PROEIS: `linhas` = o que a grade devolve; `tela_confirma` = o que
    a tela de confirmacao mostra; `sucesso` = se o site confirma a exclusao."""
    def __init__(self, linhas, tela_confirma=None, sucesso=True):
        self.linhas, self.tela_confirma, self.sucesso = linhas, tela_confirma, sucesso
        self.posts, self.excluiu = [], None

    def cliente(self):
        c = p.ProeisHTTP(login="x", password="y", gemini_api_key="", debug=False)
        c.request = lambda method, url, **kw: self._set(c, html(MENU))
        c.post_form = lambda payload, url=None: self._set(c, self._post(payload))
        return c

    def _set(self, c, soup):
        c.soup = soup
        return soup

    def _post(self, payload):
        self.posts.append(dict(payload))
        if payload.get("__EVENTTARGET") == "btnEscala":
            return html(FILTRO.format(ev="", grade=""))
        if "btnExcluir.x" in payload:
            self.excluiu = payload.get("txtJustificativa")
            alerta = "Exclusão de inscrição realizada com sucesso !" if self.sucesso else "Ação não permitida"
            return html(f"<script>alert('{alerta}');</script>")
        if payload.get("__EVENTTARGET") == "grdInscricoes":
            i = int(payload["__EVENTARGUMENT"].split("$")[1])
            ev, dt = self.tela_confirma or self.linhas[i][:2]
            return html(detalhes(ev, dt))
        if payload.get("ddlEvento") not in (None, "", "0"):
            grade = "<table id='grdInscricoes'><tr><th>Evento</th></tr>" + "".join(
                linha(i, *l) for i, l in enumerate(self.linhas)) + "</table>"
            return html(FILTRO.format(ev=EVS, grade=grade))
        return html(FILTRO.format(ev=EVS, grade=""))


ALVO = ("08 BPM - RAS", "MOTO PATRULHA SÃO FIDÉLIS", "30/12/2026 13:00:00", "Inscricao realizada por engano.")

# 1. caminho feliz (o caso real de 30/12)
s = Site([("MOTO PATRULHA SÃO FIDÉLIS", "30/12/2026 13:00:00")])
msg = s.cliente().cancel_inscricao(*ALVO)
check("sucesso" in msg, f"apaga a inscricao pedida e devolve a mensagem do site ('{msg}')")
check(s.excluiu == "Inscricao realizada por engano.", "envia a justificativa padrao que o dono pediu")
check(s.posts[1].get("txtDtEvento") == "30/12/2026" and s.posts[1].get("ddlConvenio") == "54",
      "filtra pelo convenio e pela data certos")

# 2. duas inscricoes no mesmo dia: apaga so a do horario pedido
s = Site([("MOTO PATRULHA SÃO FIDÉLIS", "30/12/2026 06:00:00"), ("MOTO PATRULHA SÃO FIDÉLIS", "30/12/2026 13:00:00")])
s.cliente().cancel_inscricao(*ALVO)
check(any(x.get("__EVENTARGUMENT") == "Delete$1" for x in s.posts),
      "com duas no mesmo dia, clica na linha do horario pedido (13h), nao na primeira")


def falha(site, args=ALVO):
    try:
        site.cliente().cancel_inscricao(*args)
        return ""
    except p.AutomationError as exc:
        return str(exc)


# 3. inscricao nao esta la: nao apaga nada
s = Site([("MOTO PATRULHA SÃO FIDÉLIS", "31/12/2026 13:00:00")])
e = falha(s)
check("achei 0" in e and s.excluiu is None, "inscricao nao encontrada: erro claro e NADA apagado")

# 4. tela de confirmacao mostra outra inscricao: aborta
s = Site([("MOTO PATRULHA SÃO FIDÉLIS", "30/12/2026 13:00:00")], tela_confirma=("RAS SÃO FIDÉLIS", "02/01/2027 06:00:00"))
e = falha(s)
check("diferente do pedido" in e and s.excluiu is None,
      "se a tela de confirmacao mostrar OUTRA inscricao, aborta sem apagar")

# 5. site recusa: nao finge sucesso
s = Site([("MOTO PATRULHA SÃO FIDÉLIS", "30/12/2026 13:00:00")], sucesso=False)
e = falha(s)
check("nao confirmou" in e and "Ação não permitida" in e, "site recusa a exclusao: devolve erro com a mensagem do site")

# 6. sem justificativa / dados incompletos
check("Justificativa" in falha(Site([]), ALVO[:3] + ("  ",)), "sem justificativa nao tenta apagar")
check("insuficientes" in falha(Site([]), ("08 BPM - RAS", "MOTO PATRULHA SÃO FIDÉLIS", "", "x")), "sem data/hora nao tenta apagar")

print()
print("=== RESULTADO:", "TODOS OS TESTES PASSARAM ===" if ok else "HOUVE FALHA ===")
sys.exit(0 if ok else 1)
