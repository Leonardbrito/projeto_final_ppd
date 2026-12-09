"""Ponto de entrada:  python main.py [usuario|espiao|mediador|mom]"""
import sys


def main() -> None:
    papel = sys.argv[1] if len(sys.argv) > 1 else ""
    if papel == "mom":  # sem interface: não precisa do Qt na máquina remota
        from app.servidor_rpc import main as servidor_rpc
        servidor_rpc(sys.argv[2:])
        return

    from app.ui import executar
    if papel == "usuario":
        from app.janela_usuario import JanelaUsuario as Janela
    elif papel == "espiao":
        from app.janela_espiao import JanelaEspiao as Janela
    elif papel == "mediador":
        from app.janela_mediador import JanelaMediador as Janela
    elif not papel:
        from app.janela_inicial import JanelaInicial as Janela
    else:
        sys.exit(__doc__)
    executar(Janela)


if __name__ == "__main__":
    main()
