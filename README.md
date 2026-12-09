# Sistema de Monitoramento de Mensagens de um Chat

Projeto Final de Programação Paralela e Distribuída (IFCE, 2026.2).
Python 3, PySide6 (Qt for Python), sockets TCP, XML-RPC e RabbitMQ.

## Arquitetura

```
Usuário 1 ─┐                        ┌──────── máquina remota ────────┐
           ├─ sockets TCP ─ Espião ─┼─ XML-RPC ─ servidor RPC        │
Usuário 2 ─┘     :5000              │   :8000        │ AMQP          │
                                    │        RabbitMQ (tópico) ──────┼─ Mediador
                                    └────────────────────── :5672 ───┘
```

## Instalação

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

No Linux com sessão X11, o Qt também exige `sudo apt install libxcb-cursor0`.

## Execução

Na máquina do MOM (precisa de Docker; o servidor RPC só precisa do `pika`):

```sh
docker compose up -d          # RabbitMQ (aguarde cerca de 20 s)
.venv/bin/python main.py mom  # servidor RPC
```

Nas demais máquinas:

```sh
.venv/bin/python main.py espiao
.venv/bin/python main.py usuario    # abrir um para cada usuário
.venv/bin/python main.py mediador
```

Sem argumento, `main.py` abre uma tela para escolher o papel.

1. No Espião, informe `http://IP_DO_MOM:8000` e clique em **Iniciar servidor**.
2. Em cada Usuário, informe um nome e o IP do Espião.
3. No Mediador, informe o IP do MOM e clique em **Assinar tópico**.

Em uma única máquina, os endereços padrão (`127.0.0.1`) já funcionam.

## Mapa do código

| Arquivo | Responsabilidade |
|---|---|
| `app/protocolo.py` | Formato das mensagens no socket (JSON, uma por linha) |
| `app/servidor_chat.py` | Servidor TCP do Espião: uma thread por usuário |
| `app/detector.py` | Busca das palavras suspeitas |
| `app/cliente_rpc.py` | Chamada remota do Espião, com fila e reenvio |
| `app/servidor_rpc.py` | Servidor XML-RPC na máquina do MOM |
| `app/mom.py` | Tópico, fila durável e publicação no RabbitMQ |
| `app/assinante.py` | Consumo das notificações pelo Mediador |
| `app/janela_*.py` | Interfaces Qt |

## Caminho de uma mensagem

1. O Usuário envia `{"tipo":"msg","texto":"..."}` pelo socket.
2. O Espião repassa a todos os conectados e inspeciona o texto.
3. Havendo palavra suspeita, o alerta entra em uma fila local e uma thread chama
   `publicar(alerta)` por XML-RPC.
4. O servidor RPC publica no *exchange* `chat.monitoramento` (tipo `topic`),
   com a chave `alerta.suspeito`, como mensagem persistente.
5. O RabbitMQ copia o alerta para a fila de cada mediador inscrito (`alerta.#`).
6. O Mediador recebe, mostra na tabela e confirma (`ack`).

## Decisões de projeto

- **Delimitação no TCP:** o TCP é um fluxo de bytes; o `\n` separa as mensagens.
- **Threads e Qt:** as operações de rede rodam fora da thread da interface, que é
  atualizada apenas por *signals*.
- **Concorrência:** um `Lock` protege a lista de clientes e a escrita nos sockets.
- **Por que há um servidor RPC:** o RabbitMQ fala AMQP, e o enunciado pede
  RMI/RPC entre Espião e MOM.
- **Armazenamento:** exchange, fila e mensagens são duráveis. Com o Mediador
  fechado, os alertas ficam na fila `fila.mediador` até ele voltar.
- **MOM fora do ar:** o Espião guarda os alertas em memória e tenta de novo.
- **Vários mediadores:** cada nome diferente cria sua própria fila e recebe uma
  cópia dos alertas publicados a partir da primeira assinatura.

## Demonstração do armazenamento

1. Feche o Mediador e envie uma mensagem suspeita.
2. Abra `http://IP_DO_MOM:15672` (usuário e senha `ppd`), aba *Queues*:
   `fila.mediador` mostra a mensagem pendente.
3. Abra o Mediador e assine: o alerta aparece.

## Limitações

Credenciais fixas (`ppd`/`ppd`) e tráfego sem criptografia ou autenticação no
chat e no RPC: use apenas em rede local de laboratório.
