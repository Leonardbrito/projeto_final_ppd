"""Teste de ponta a ponta (como rodar: dados/CONTEXTO.md).

ATENÇÃO: esvazia a fila 'fila.mediador' antes de começar.
"""
import os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# Janelas sem tela e configurações isoladas das do uso normal
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
from PySide6.QtWidgets import QApplication
from app import detector, mom
from app.ui import ESTILO
from app.janela_usuario import JanelaUsuario
from app.janela_espiao import JanelaEspiao
from app.janela_mediador import JanelaMediador
S = tempfile.mkdtemp()  # capturas das janelas
c = mom.conectar("127.0.0.1"); canal = c.channel()
canal.queue_purge(mom.declarar(canal, mom.FILA_PADRAO)); c.close()
app = QApplication([]); app.setStyle("Fusion"); app.setStyleSheet(ESTILO)

def ate(cond, seg=15, o_que=""):
    fim = time.time() + seg
    while time.time() < fim:
        app.processEvents()
        if cond(): print("OK  ", o_que); return
        time.sleep(0.02)
    sys.exit("FALHOU: " + o_que)

assert detector.encontrar("Tem uma MUNIÇÃO no armário", ["municao", "arma"]) == ["municao"]
print("OK   detector")
esp = JanelaEspiao(); esp.url.setText("http://127.0.0.1:8000"); esp.show(); esp.alternar_servidor()
us = []
for n in ("Ana", "Bruno"):
    u = JanelaUsuario(); u.nome.setText(n); u.show(); u.alternar_conexao(); us.append(u)
    ate(lambda: u.sock is not None, o_que=f"{n} conectou")
a, b = us
ate(lambda: a.usuarios.count() == 2 and b.usuarios.count() == 2, o_que="lista de usuários")
dup = JanelaUsuario(); dup.nome.setText("Ana"); dup.alternar_conexao()
ate(lambda: "já está em uso" in dup.status.text() and dup.sock is None and dup.botao_conectar.isEnabled(), o_que="nome repetido recusado")

def diz(u, t): u.entrada.setText(t); u.enviar()
diz(a, "oi <b>Bruno</b>")
ate(lambda: "oi <b>Bruno</b>" in b.conversa.toPlainText(), o_que="chat entre usuários, HTML escapado")
# mediador ainda fechado: o alerta deve ficar guardado no MOM
diz(a, "vamos planejar o ataque")
ate(lambda: "entregue ao MOM" in esp.status.text(), 30, "alerta via RPC")
c = mom.conectar("127.0.0.1"); n = c.channel().queue_declare("fila.mediador", passive=True).method.message_count; c.close()
assert n == 1, n; print("OK   alerta armazenado na fila sem mediador")
med = JanelaMediador(); med.show(); med.alternar()
ate(lambda: med.tabela.rowCount() == 1, o_que="mediador recebeu o alerta pendente")
diz(b, "me passa a senha da conta")
ate(lambda: med.tabela.rowCount() == 2, o_que="notificação em tempo real")
esp.nova.setText("pizza"); esp.adicionar_palavra(); diz(a, "quero pizza")
ate(lambda: med.tabela.rowCount() == 3, o_que="palavra nova na interface do espião")
for nome, w in (("espiao", esp), ("usuario", b), ("mediador", med)):
    app.processEvents(); w.grab().save(f"{S}/{nome}.png")
a.alternar_conexao()
ate(lambda: a.sock is None and b.usuarios.count() == 1, o_que="saída de usuário")
esp.alternar_servidor()
ate(lambda: b.sock is None, o_que="parar servidor desconecta clientes")
esp.alternar_servidor()
ate(lambda: esp.servidor is not None, o_que="servidor reinicia na mesma porta")
med.close(); esp.close(); print("TUDO OK. Capturas em", S)
