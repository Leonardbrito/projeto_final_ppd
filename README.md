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

## Como o chat funciona (Usuário ↔ Usuário)

Os usuários **não se conectam entre si**: a topologia é em estrela. Cada um abre
um socket TCP só com o Espião, que mantém o dicionário `nome → socket` e
retransmite cada mensagem a todos, inclusive a quem enviou. É assim que a
mensagem aparece na tela do remetente: o cliente não a desenha localmente.

```
Usuário 1 ─┐
           ├─► Espião (servidor_chat) ─► reenvia a TODOS os sockets conectados
Usuário 2 ─┘
```

Tipos de mensagem (JSON em uma linha, terminada por `\n`):

| Sentido | Tipo | Campos |
|---|---|---|
| Usuário → Espião | `entrar` | `nome` |
| Usuário → Espião | `msg` | `texto` |
| Espião → Usuário | `msg` | `de`, `texto`, `hora` |
| Espião → Usuário | `sistema` | `texto` ("X entrou", "X saiu") |
| Espião → Usuário | `usuarios` | `lista` (nomes conectados) |
| Espião → Usuário | `erro` | `texto` (ex.: nome já em uso) |

Não há mensagem privada: o protocolo não tem destinatário, e toda `msg` vai para
todos.

| Etapa | Arquivo : linha | Função | O que faz |
|---|---|---|---|
| Conectar | `app/janela_usuario.py:87-92` | `_rede()` | Thread do cliente: `create_connection` ao Espião e envio de `{"tipo":"entrar","nome":...}`. |
| Aceitar | `app/servidor_chat.py:34-41` | `_aceitar()` | Laço de `accept()`; cada conexão ganha uma thread `_atender`. |
| Registrar | `app/servidor_chat.py:52-59` | `_atender()` | Dentro do `Lock`, recusa nome repetido (`erro`) ou guarda `_clientes[nome] = sock`. |
| Avisar | `app/servidor_chat.py:83-88` | `_anunciar()` | Envia a todos "X entrou" (`sistema`) e a lista atualizada (`usuarios`). |
| Enviar | `app/janela_usuario.py:142-150` | `enviar()` | Monta `{"tipo":"msg","texto":...}` (máx. 2000 caracteres) e envia pelo socket. |
| Receber no servidor | `app/servidor_chat.py:64-71` | laço em `_atender()` | Lê a `msg`, descarta tipo inválido ou texto vazio, acrescenta `de` e `hora`. |
| Retransmitir | `app/servidor_chat.py:90-96` | `_difundir()` | Percorre todos os sockets, dentro do `Lock`, e envia a mensagem a cada um. |
| Inspecionar | `app/servidor_chat.py:72` | `ao_mensagem` | Entrega o texto ao Espião para o detector. Roda **depois** da difusão, que não espera a checagem. |
| Receber no cliente | `app/janela_usuario.py:98-99` | `_rede()` | Laço `for dados in receber(sock)`; cada mensagem vira um *signal* (`recebido.emit`). |
| Exibir | `app/janela_usuario.py:123-132` | `tratar()` | Na thread da interface, escreve na tela (azul se for a própria, verde se for de outro), com `escape()`. |
| Sair | `app/servidor_chat.py:75-81` | `finally` de `_atender()` | Fecha o socket, remove o usuário do dicionário e avisa os demais ("X saiu"). |

## Pipeline completo: de "ola" ao alerta no Mediador

Qualquer mensagem percorre a **parte comum** (1 a 10). O caminho só se divide
quando o Espião inspeciona o texto: sem palavra suspeita, termina ali (**A**); com
palavra suspeita, segue pelo RPC e pelo MOM até o Mediador (**B**).

```
                                    ┌─► Usuário 1 (tela)
Usuário 1 ─TCP─► Espião ─difunde─►  ├─► Usuário 2 (tela)
 "ola"            │                 └─► (todos, inclusive quem enviou)
                  │
                  └─► inspeciona ─► sem palavra suspeita ─► FIM
                              │
                              └─► com palavra suspeita ─RPC─► servidor RPC ─► RabbitMQ ─► Mediador
```

**Parte comum (qualquer mensagem, inclusive "ola")**

| # | Arquivo : linha | Thread | O que faz |
|---|---|---|---|
| 1 | `app/janela_usuario.py:142-147` `enviar()` | Interface do Usuário | Monta `{"tipo":"msg","texto":"ola"}` e chama `protocolo.enviar`. |
| 2 | `app/protocolo.py:18-20` `enviar()` | Interface do Usuário | Dicionário → JSON + `\n` → bytes UTF-8 → `sock.sendall`. |
| 3 | Rede TCP | n/a | Os bytes viajam do socket do Usuário ao do Espião (porta 5000). |
| 4 | `app/servidor_chat.py:64-67` laço em `_atender()` | `_atender` (uma por usuário) | `receber()` lê até o `\n`. Tipo errado ou texto vazio é descartado. |
| 5 | `app/servidor_chat.py:68` | `_atender` | Carimba a hora do servidor. |
| 6 | `app/servidor_chat.py:70-71, 90-96` `_difundir()` | `_atender` | Monta `{"tipo":"msg","de":...,"texto":...,"hora":...}` e envia a **todos** os sockets, dentro do `Lock`. |
| 7 | `app/janela_usuario.py:98-99` → `:123-132` | `_rede` → interface | Cada Usuário recebe o JSON, emite o signal `recebido`, e `tratar()` escreve na tela (azul a própria, verde a dos outros). |
| 8 | `app/servidor_chat.py:72` `ao_mensagem` | `_atender` | Entrega `(nome, texto, hora)` ao Espião. A função é `mensagem.emit` (`janela_espiao.py:88`), então vira um signal e atravessa para a interface do Espião. |
| 9 | `app/janela_espiao.py:120-121` `inspecionar()` | Interface do Espião | Chama `detector.encontrar(texto, palavras)`. |
| 10 | `app/detector.py:12-19` `encontrar()` | Interface do Espião | Tira acentos e maiúsculas e busca a **palavra inteira** (`arma` não casa com `armário`). Devolve as palavras achadas. |

**Caminho A: "ola" (nada suspeito)**

| # | Arquivo : linha | O que faz |
|---|---|---|
| 11A | `app/janela_espiao.py:122-123, 129` | `achadas` vem vazia: o Espião só escreve a linha normal na própria tela. **Fim.** Nada sai para o RPC nem para o RabbitMQ. |

**Caminho B: "tem uma bomba aqui" (suspeita)**

| # | Arquivo : linha | Thread | O que faz |
|---|---|---|---|
| 11B | `app/janela_espiao.py:124-129` | Interface do Espião | `achadas = ["bomba"]`. A linha fica em vermelho com `⚠` e a palavra, e chama `publicador.publicar({"usuario","texto","hora","palavras"})`. |
| 12 | `app/cliente_rpc.py:23-24` `publicar()` | Interface do Espião | Só põe o alerta numa `queue.Queue` local e **retorna**: a tela nunca espera pela rede. |
| 13 | `app/cliente_rpc.py:26-34` `_trabalhar()` | Thread do RPC | Tira o alerta da fila e faz `remoto.publicar(notificacao)` por XML-RPC (porta 8000, timeout de 8 s). |
| 14 | `app/servidor_rpc.py:19-22` `publicar()` | Servidor RPC (máquina do MOM) | Recebe o dicionário, chama `mom.publicar` e imprime `publicado no tópico: {...}`. |
| 15 | `app/mom.py:31-44` `publicar()` | Servidor RPC | Conexão AMQP, garante exchange e fila, `confirm_delivery` e `basic_publish` com a chave `alerta.suspeito` e `Persistent`. |
| 16 | RabbitMQ | Broker | O exchange `chat.monitoramento` compara a chave `alerta.suspeito` com o binding `alerta.#` e **copia o alerta** para `fila.<mediador>`, gravando em disco. |
| 17 | `app/assinante.py:37-52` `_consumir()` | `Assinante` | O broker empurra a mensagem. Decodifica o JSON, emite o signal `alerta` e **só depois** faz `basic_ack`. |
| 18 | `app/janela_mediador.py:75` `mostrar()` | Interface do Mediador | Insere a linha na tabela. |

Falhas no caminho B: se o RPC falhar (por exemplo, erro 111 com o servidor RPC
fora do ar), o Espião mostra "Falha no RPC... Nova tentativa em 3 s" e reenvia o
mesmo alerta até conseguir (`cliente_rpc.py:39-42`). Se o Mediador estiver
fechado, o passo 16 mantém o alerta em `fila.mediador` até ele voltar.

Duas coisas para deixar claras:

1. **O usuário recebe a mensagem antes da inspeção.** A difusão (passo 6) vem
   antes do `ao_mensagem` (passo 8), e o chat não espera nem o detector nem o
   RPC. Um MOM fora do ar nunca atrasa a conversa.
2. **Cada etapa traduz o mesmo dado:** dicionário → JSON em bytes (socket) →
   chamada de função (RPC) → mensagem persistente (AMQP) → linha na tabela.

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

---

# Roteiro de explicação (pipeline de execução)

⭐ = ponto que o professor muito provavelmente vai perguntar.
Os números de linha valem para a versão atual do código: se editar um arquivo,
confira de novo.

## A frase de abertura (30 s)

> "Os usuários abrem sockets TCP com o Espião, que repassa cada mensagem a todos
> e a inspeciona. Se achar palavra suspeita, chama por RPC um servidor na máquina
> do MOM, que publica o alerta em um tópico do RabbitMQ. O Mediador assina esse
> tópico e mostra o alerta. Como a fila é durável, o alerta não se perde se o
> Mediador estiver fechado."

```
Usuário ─TCP:5000─► Espião ─XML-RPC:8000─► servidor RPC ─AMQP─► RabbitMQ ─AMQP─► Mediador
 (janela_usuario)  (servidor_chat)        (servidor_rpc)         (mom.py)       (assinante)
```

## Fase 1: Como cada programa sobe

| # | Arquivo : linha | Função | O que faz |
|---|---|---|---|
| 1 | `main.py:5` | `main()` | Lê o argumento (`mom`, `usuario`, `espiao`, `mediador`) e escolhe o papel. Cada papel é um **processo separado**. |
| 2 | `main.py:7-10` | ramo `mom` | Roda o servidor RPC **sem importar o Qt**, porque a máquina remota não precisa de interface. |
| 3 | `main.py:23` | `executar(Janela)` | Entrega a janela escolhida ao Qt. |
| 4 | `app/ui.py:18` | `executar()` | Cria o `QApplication`, aplica o estilo, chama `janela.show()` e entra no laço de eventos (`app.exec()`, linha 24). |
| 5 ⭐ | `app/servidor_rpc.py:12` | `main()` | Sobe o servidor do MOM. Define `publicar` (l.19) e `ping` (l.24), cria o `SimpleXMLRPCServer` em `0.0.0.0:8000` (l.28), registra as funções (l.29-30) e fica em `serve_forever()` (l.34). |
| 6 ⭐ | `app/janela_espiao.py:81` | `alternar_servidor()` | Botão "Iniciar servidor". Cria o `ServidorChat` passando as funções de retorno (l.88), chama `iniciar(porta)` (l.91) e guarda a URL do RPC no publicador (l.96). |
| 7 ⭐ | `app/servidor_chat.py:20` | `iniciar()` | `socket.create_server(("0.0.0.0", porta))` (l.22) e dispara a thread `_aceitar` (l.23). `0.0.0.0` aceita conexões de outras máquinas. |
| 8 ⭐ | `app/servidor_chat.py:34` | `_aceitar()` | Laço de `accept()` (l.37). Para **cada conexão cria uma thread** `_atender` (l.40). |

## Fase 2: Como um usuário entra

| # | Arquivo : linha | Função | O que faz |
|---|---|---|---|
| 9 | `app/janela_usuario.py:72` | `alternar_conexao()` | Botão "Conectar". Valida o nome e inicia a thread `_rede` (l.82), para a interface não travar. |
| 10 ⭐ | `app/janela_usuario.py:87` | `_rede()` | Thread do cliente: `create_connection` (l.90), envia `{"tipo":"entrar"}` (l.92) e fica num laço `for dados in receber(sock)` (l.98). Cada mensagem recebida vira um **signal** (`recebido.emit`, l.99). |
| 11 ⭐ | `app/servidor_chat.py:43` | `_atender()` | Thread do servidor para aquele usuário. Lê a 1ª mensagem (l.47-48), valida o nome (l.49-51), e **dentro do Lock** recusa nome repetido (l.52-59). Se aceito, registra o log e chama `_anunciar` (l.61-62). |
| 12 | `app/servidor_chat.py:83` | `_anunciar()` | Envia a todos o aviso "X entrou" e a lista de usuários atualizada. |
| 13 ⭐ | `app/protocolo.py:18` / `:23` | `enviar()` / `receber()` | **Formato das mensagens.** `enviar`: JSON + `\n` (l.19-20). `receber`: gerador que lê **uma linha por vez** (`readline`, l.27) e devolve um dicionário. O TCP é um fluxo de bytes sem fronteira de mensagem, e o `\n` é o delimitador. |

## Fase 3: O caminho de uma mensagem (o miolo da apresentação)

| # | Arquivo : linha | Função | O que faz |
|---|---|---|---|
| 14 | `app/janela_usuario.py:142` | `enviar()` | Monta `{"tipo":"msg","texto":...}` e manda pelo socket (l.147). |
| 15 ⭐ | `app/servidor_chat.py:64-72` | laço em `_atender()` | Lê a mensagem, carimba a hora (l.68), **(1)** `_difundir` a todos (l.70) e **(2)** `ao_mensagem` para o Espião inspecionar (l.72). |
| 16 ⭐ | `app/servidor_chat.py:90` | `_difundir()` | Percorre todos os sockets conectados e envia. Fica **dentro do Lock** (l.91), porque várias threads escrevem nos mesmos sockets. |
| 17 | `app/janela_usuario.py:123` | `tratar()` | Recebe o signal e desenha a mensagem na tela. Usa `escape()` (l.129-132) para o texto não ser interpretado como HTML. |
| 18 ⭐ | `app/janela_espiao.py:120` | `inspecionar()` | Chega aqui pelo signal `mensagem` (ponte da thread de rede para a thread da interface). Chama o detector (l.121). Se achou, pinta de vermelho (l.125-126) e chama `publicador.publicar` (l.127). |
| 19 ⭐ | `app/detector.py:12` | `encontrar()` | Busca de **palavra inteira** com regex `(?<!\w)palavra(?!\w)` (l.18): "arma" não dispara em "armário". Antes, `normalizar` (l.6) põe em minúsculas e tira acentos (l.8-9). |

## Fase 4: Espião → MOM (RPC)

| # | Arquivo : linha | Função | O que faz |
|---|---|---|---|
| 20 | `app/cliente_rpc.py:23` | `publicar()` | Só coloca o alerta numa `queue.Queue` (l.24) e retorna. A interface nunca espera pela rede. |
| 21 ⭐ | `app/cliente_rpc.py:26` | `_trabalhar()` | Thread consumidora da fila local. Pega o alerta (l.29), abre um `ServerProxy` (l.32) e faz a **chamada remota** `remoto.publicar(notificacao)` (l.34). Se falhar, espera 3 s e **tenta de novo** (l.39-42), sem perder o alerta. |
| 22 | `app/cliente_rpc.py:7` | `_ComTimeout` | Timeout de 8 s, para o RPC não ficar pendurado se o MOM sumir. |
| 23 ⭐ | `app/servidor_rpc.py:19` | `publicar()` | Lado servidor do RPC. Recebe o dicionário e chama `mom.publicar` (l.20). Se o RabbitMQ falhar, a exceção volta ao cliente como `Fault`, e o Espião reenvia. |

## Fase 5: Armazenamento no MOM (RabbitMQ)

| # | Arquivo : linha | Função | O que faz |
|---|---|---|---|
| 24 ⭐ | `app/mom.py:31` | `publicar()` | Abre conexão AMQP (l.32), **garante a fila** (l.37), liga `confirm_delivery` (l.38) para o broker confirmar o recebimento e faz `basic_publish` com `delivery_mode=Persistent` (l.39-44), que grava em disco. |
| 25 ⭐ | `app/mom.py:22` | `declarar()` | Cria **exchange `topic` durável** (l.25), **fila durável** `fila.<nome>` (l.26) e o **binding** com o padrão `alerta.#` (l.27). |
| 26 | `app/mom.py:6-8` | constantes | `TOPICO="chat.monitoramento"`, `CHAVE="alerta.suspeito"` (usada ao publicar), `PADRAO="alerta.#"` (usado ao assinar). |

O alerta passa por exchange (tópico), routing key e fila, nesta ordem: o
publicador entrega ao **exchange**, o exchange compara a **chave**
`alerta.suspeito` com o padrão `alerta.#` de cada **binding** e copia para as
filas que casam.

## Fase 6: Mediador (Subscriber)

| # | Arquivo : linha | Função | O que faz |
|---|---|---|---|
| 27 | `app/janela_mediador.py:55` | `alternar()` | Botão "Assinar tópico". Cria o `Assinante` (l.62) e chama `start()` (l.65). |
| 28 ⭐ | `app/assinante.py:19` | `run()` | Thread que conecta ao RabbitMQ (l.23), declara a mesma fila (l.26) e consome (l.28). Se cair, espera 3 s e reconecta (l.32-35). |
| 29 ⭐ | `app/assinante.py:37` | `_consumir()` | `canal.consume` (l.40): o **broker empurra** as mensagens. Decodifica o JSON (l.46), entrega à interface (l.48) e só então faz `basic_ack` (l.52). **Sem o ack, a mensagem continua na fila.** |
| 30 | `app/janela_mediador.py:75` | `mostrar()` | Signal na thread da interface: insere a linha na tabela (l.76-89). |

## Mapa de threads (quem roda onde)

| Thread | Onde nasce | O que faz |
|---|---|---|
| Interface (principal) | `ui.py:24` | Só desenha. Recebe tudo por **signals**. |
| `_aceitar` | `servidor_chat.py:23` | `accept()` em laço. |
| `_atender` (uma por usuário) | `servidor_chat.py:40` | Lê o socket daquele usuário e difunde. |
| `_rede` (uma por Usuário) | `janela_usuario.py:82` | Conecta e recebe. |
| `_trabalhar` | `cliente_rpc.py:21` | Esvazia a fila local e chama o RPC. |
| `Assinante` | `janela_mediador.py:65` | Consome do RabbitMQ. |

Regra de ouro: **thread de rede nunca mexe na tela**. Ela emite um `Signal`, e o
Qt executa o método na thread da interface.

## Perguntas prováveis, com a resposta curta

**Onde estão os sockets?** `protocolo.py` (enviar/receber), `servidor_chat.py:22`
(servidor) e `janela_usuario.py:90` (cliente).

**Onde está o RPC?** Cliente em `cliente_rpc.py:34`, servidor em
`servidor_rpc.py:28-30`. É XML-RPC da biblioteca padrão: o Espião chama
`remoto.publicar(...)` como se fosse uma função local.

**Onde está o MOM e o tópico?** RabbitMQ em Docker (`docker-compose.yml`). O
tópico é o exchange `chat.monitoramento`, declarado em `mom.py:25`.

**Onde está o publish/subscribe?** O publicador é `mom.py:39`. O assinante é
`assinante.py:40`. Eles não se conhecem: só compartilham o tópico.

**Por que há um servidor RPC se já existe o RabbitMQ?** O enunciado exige RPC
entre Espião e MOM, e o RabbitMQ fala AMQP. O servidor RPC é a "porta de
entrada" que traduz a chamada remota em publicação.

**Por que `\n` no protocolo?** O TCP não preserva fronteiras de mensagem. Sem um
delimitador, duas mensagens podem chegar coladas ou uma pode chegar partida.

**Por que uma thread por usuário?** `recv` bloqueia. Sem threads, um usuário
parado travaria todos os outros.

**Para que serve o `Lock`?** A lista de clientes e a escrita nos sockets são
acessadas por várias threads. Sem a trava há condição de corrida: dois usuários
com o mesmo nome entrariam juntos, ou duas mensagens se misturariam no mesmo
socket (`servidor_chat.py:52` e `:91`).

**Por que usar Signals do Qt?** Os widgets só podem ser alterados pela thread da
interface. O signal faz a travessia entre threads com segurança.

**E se o MOM cair?** O Espião não perde o alerta: ele fica na fila local e é
reenviado a cada 3 s (`cliente_rpc.py:39-42`).

**E se o Mediador estiver fechado?** A mensagem fica em `fila.mediador` porque
exchange, fila e mensagem são duráveis (`mom.py:25,26,44`). A fila é criada já
na publicação (`mom.py:37`), então não depende de o Mediador ter aberto antes.

**E se o RabbitMQ reiniciar?** Os dados ficam no volume Docker `dados_mom`, e
a mensagem persistente sobrevive.

**Para que serve o `ack`?** Confirma que o Mediador processou a mensagem. Se o
Mediador cair antes do ack, o RabbitMQ reentrega.

**Para que serve o `confirm_delivery`?** O broker confirma ao publicador que
recebeu a mensagem. Se não confirmar, `basic_publish` levanta erro, o RPC
devolve `Fault` e o Espião tenta de novo.

**Dois mediadores recebem o mesmo alerta?** Se tiverem nomes diferentes, sim: cada
nome cria sua própria fila ligada ao mesmo tópico, e o exchange copia o alerta
para as duas. Com o mesmo nome, eles **dividem** as mensagens.

**Por que `0.0.0.0`?** Aceitar conexões em qualquer interface de rede, não só
no `localhost`. Sem isso, outra máquina não alcança o Espião nem o servidor RPC.

## Demonstração sugerida (5 min)

1. Mostrar o `docker compose up -d` e o painel `http://IP:15672` (`ppd`/`ppd`).
2. Subir `main.py mom`, Espião, dois Usuários e Mediador.
3. Conversar e mostrar as duas telas (**sockets**).
4. Enviar "tem uma bomba aqui": destaque no Espião, linha na tabela do
   Mediador e log no terminal do `mom` (**RPC + tópico**).
5. Fechar o Mediador, enviar outra suspeita e mostrar a mensagem em
   *Queues → fila.mediador* (**armazenamento**). Reabrir e assinar: o alerta aparece.
6. Abrir o código e percorrer as fases 3 a 6 acima.
