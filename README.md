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
| Conectar | `app/janela_usuario.py:87-92` | `_rede()` | Quando o usuário clica em Conectar, uma thread própria abre a conexão TCP com o Espião e envia uma mensagem de entrada com o nome escolhido. Isso roda fora da thread da tela, para a janela não travar. |
| Aceitar | `app/servidor_chat.py:34-41` | `_aceitar()` | O Espião fica esperando novas conexões. A cada usuário que chega, ele cria uma thread só para atender aquele usuário. |
| Registrar | `app/servidor_chat.py:52-59` | `_atender()` | O Espião verifica se o nome já está em uso. Se estiver, responde com um erro e encerra a conexão. Se estiver livre, guarda o nome junto com o socket do usuário. Essa verificação fica dentro de um Lock, para dois usuários não entrarem com o mesmo nome ao mesmo tempo. |
| Avisar | `app/servidor_chat.py:83-88` | `_anunciar()` | Depois de aceitar o usuário, o Espião avisa todos que ele entrou e envia a lista atualizada de quem está conectado. |
| Enviar | `app/janela_usuario.py:142-150` | `enviar()` | Quando o usuário envia uma mensagem, o cliente monta um pacote com o tipo mensagem e o texto, limitado a 2000 caracteres, e o manda pelo socket. |
| Receber no servidor | `app/servidor_chat.py:64-71` | laço em `_atender()` | A thread daquele usuário lê a mensagem que chegou. Se o tipo for inválido ou o texto estiver vazio, ela é descartada. Caso contrário, o servidor acrescenta quem enviou e a hora. |
| Retransmitir | `app/servidor_chat.py:90-96` | `_difundir()` | O Espião percorre todos os usuários conectados e envia a mensagem a cada um, inclusive a quem enviou. Isso é feito dentro de um Lock, para duas mensagens não se misturarem no mesmo socket. |
| Inspecionar | `app/servidor_chat.py:72` | `ao_mensagem` | Logo depois de retransmitir, o Espião entrega o texto à própria interface para procurar palavras suspeitas. Como isso vem depois da retransmissão, a conversa não espera pela checagem. |
| Receber no cliente | `app/janela_usuario.py:98-99` | `_rede()` | A thread de rede de cada usuário fica lendo o que chega do Espião. Cada mensagem recebida vira um sinal do Qt, que leva o dado até a thread da interface. |
| Exibir | `app/janela_usuario.py:123-132` | `tratar()` | A thread da interface escreve a mensagem na tela: em azul, se for do próprio usuário, e em verde, se for de outro. O texto é escapado para nunca ser interpretado como HTML. |
| Sair | `app/servidor_chat.py:75-81` | `finally` de `_atender()` | Quando a conexão termina, o Espião fecha o socket, remove o usuário da lista e avisa os demais que ele saiu. |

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
| 1 | `app/janela_usuario.py:142-147` `enviar()` | Interface do Usuário | O usuário digita e envia. O programa monta um pacote com o tipo mensagem e o texto, e chama a função que envia pelo socket. |
| 2 | `app/protocolo.py:18-20` `enviar()` | Interface do Usuário | O pacote é convertido em texto JSON, recebe uma quebra de linha no final para marcar onde a mensagem termina, é transformado em bytes e enviado pelo TCP. |
| 3 | Rede TCP | n/a | Os bytes viajam pela rede, do socket do usuário até o socket do Espião, na porta 5000. |
| 4 | `app/servidor_chat.py:64-67` laço em `_atender()` | `_atender` (uma por usuário) | No Espião, a thread responsável por aquele usuário lê até a quebra de linha e reconstrói a mensagem. Se o tipo estiver errado ou o texto vazio, a mensagem é descartada. |
| 5 | `app/servidor_chat.py:68` | `_atender` | O Espião acrescenta a hora usando o relógio dele próprio. Assim todos veem a mesma hora, e o cliente não consegue forjá-la. |
| 6 | `app/servidor_chat.py:70-71, 90-96` `_difundir()` | `_atender` | O Espião monta a mensagem final, com quem enviou, o texto e a hora, e a envia a todos os usuários conectados, dentro de um Lock. |
| 7 | `app/janela_usuario.py:98-99` → `:123-132` | `_rede` → interface | Cada usuário recebe a mensagem, e a thread de rede avisa a interface por um sinal do Qt. A interface então escreve na tela, em azul se for a própria mensagem e em verde se for de outro usuário. |
| 8 | `app/servidor_chat.py:72` `ao_mensagem` | `_atender` | Depois da retransmissão, o Espião entrega nome, texto e hora à própria interface. Isso é feito por um sinal do Qt, que leva o dado da thread de rede para a thread da interface do Espião. |
| 9 | `app/janela_espiao.py:120-121` `inspecionar()` | Interface do Espião | A interface do Espião chama o detector para ver se o texto tem alguma palavra suspeita. |
| 10 | `app/detector.py:12-19` `encontrar()` | Interface do Espião | O detector ignora maiúsculas e acentos e procura a palavra inteira. Assim, "arma" não é encontrada dentro de "armário". Ele devolve a lista de palavras suspeitas que achou. |

**Caminho A: "ola" (nada suspeito)**

| # | Arquivo : linha | O que faz |
|---|---|---|
| 11A | `app/janela_espiao.py:122-123, 129` | Nenhuma palavra suspeita foi encontrada, então o Espião apenas mostra a mensagem normal na própria tela. **Aqui termina o caminho:** nada vai para o RPC nem para o RabbitMQ. |

**Caminho B: "tem uma bomba aqui" (suspeita)**

| # | Arquivo : linha | Thread | O que faz |
|---|---|---|---|
| 11B | `app/janela_espiao.py:124-129` | Interface do Espião | O detector achou uma palavra suspeita, por exemplo "bomba". O Espião pinta a linha de vermelho, com um aviso e a palavra encontrada, e entrega o alerta ao publicador, com usuário, texto, hora e palavras. |
| 12 | `app/cliente_rpc.py:23-24` `publicar()` | Interface do Espião | O publicador apenas coloca o alerta em uma fila local e retorna na hora. Assim a tela nunca fica esperando pela rede. |
| 13 | `app/cliente_rpc.py:26-34` `_trabalhar()` | Thread do RPC | Uma thread separada tira o alerta da fila e faz a chamada remota por XML-RPC ao servidor da máquina do MOM, na porta 8000, esperando no máximo 8 segundos. Se falhar, ela tenta de novo. |
| 14 | `app/servidor_rpc.py:19-22` `publicar()` | Servidor RPC (máquina do MOM) | O servidor RPC recebe o alerta, pede ao módulo do MOM que o publique e escreve no terminal que o alerta foi publicado no tópico. |
| 15 | `app/mom.py:31-44` `publicar()` | Servidor RPC | O servidor conecta ao RabbitMQ, garante que o tópico e a fila existem e pede ao broker uma confirmação de recebimento. Então publica o alerta com a chave `alerta.suspeito`, como mensagem persistente, ou seja, gravada em disco. |
| 16 | RabbitMQ | Broker | O RabbitMQ compara a chave da mensagem com o padrão `alerta.#` de cada fila ligada ao tópico e copia o alerta para a fila de cada mediador inscrito, gravando em disco. |
| 17 | `app/assinante.py:37-52` `_consumir()` | `Assinante` | O RabbitMQ empurra a mensagem para o Mediador, que decodifica o JSON e a envia à interface por um sinal do Qt. Só depois disso o Mediador confirma o recebimento, o chamado ack, e o RabbitMQ apaga a mensagem da fila. |
| 18 | `app/janela_mediador.py:75` `mostrar()` | Interface do Mediador | A interface do Mediador insere o alerta como uma nova linha na tabela. |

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
| 1 | `main.py:5` | `main()` | O programa lê o argumento da linha de comando, que pode ser mom, usuario, espiao ou mediador, e escolhe o papel. Cada papel é um processo separado. |
| 2 | `main.py:7-10` | ramo `mom` | No papel mom, o programa sobe só o servidor RPC e nem carrega o Qt, porque a máquina remota do MOM não precisa de interface gráfica. |
| 3 | `main.py:23` | `executar(Janela)` | Nos outros papéis, o programa entrega a janela escolhida ao Qt. |
| 4 | `app/ui.py:18-24` | `executar()` | O Qt cria a aplicação, aplica o estilo visual, mostra a janela e entra no laço de eventos, que mantém a tela viva, atendendo cliques e sinais. |
| 5 ⭐ | `app/servidor_rpc.py:12-34` | `main()` | Este é o servidor do MOM. Ele define duas funções disponíveis para chamada remota: publicar e ping, que só testa a conexão com o RabbitMQ. Cria o servidor XML-RPC escutando em qualquer interface, na porta 8000, registra as funções e fica atendendo chamadas para sempre. |
| 6 ⭐ | `app/janela_espiao.py:81-96` | `alternar_servidor()` | Quando o Espião clica em Iniciar servidor, a janela cria o servidor de chat e passa a ele as funções de retorno, que são os sinais da interface. Depois manda o servidor escutar na porta escolhida e guarda o endereço do servidor RPC, para usar nos alertas. |
| 7 ⭐ | `app/servidor_chat.py:20-24` | `iniciar()` | O servidor de chat abre um socket TCP escutando em 0.0.0.0, o que permite conexões vindas de outras máquinas, e dispara a thread que aceita os usuários. |
| 8 ⭐ | `app/servidor_chat.py:34-41` | `_aceitar()` | Essa thread fica num laço esperando conexões. Para cada usuário que chega, ela cria uma nova thread só para atendê-lo. |

## Fase 2: Como um usuário entra

| # | Arquivo : linha | Função | O que faz |
|---|---|---|---|
| 9 | `app/janela_usuario.py:72-85` | `alternar_conexao()` | Quando o usuário clica em Conectar, o programa confere se o nome foi preenchido e inicia uma thread de rede, para a interface não travar enquanto conecta. |
| 10 ⭐ | `app/janela_usuario.py:87-102` | `_rede()` | Essa thread abre a conexão com o Espião, envia a mensagem de entrada com o nome e fica num laço lendo tudo o que o Espião mandar. Cada mensagem recebida vira um sinal do Qt, que leva o dado até a interface. |
| 11 ⭐ | `app/servidor_chat.py:43-62` | `_atender()` | Esta é a thread do servidor dedicada àquele usuário. Ela lê a primeira mensagem e valida o nome. Dentro de um Lock, recusa o nome se ele já estiver em uso. Se aceitar, registra no log e avisa a todos que o usuário entrou. |
| 12 | `app/servidor_chat.py:83-88` | `_anunciar()` | O Espião envia a todos o aviso de que o usuário entrou e a lista atualizada de quem está conectado. |
| 13 ⭐ | `app/protocolo.py:18-32` | `enviar()` / `receber()` | Aqui está o formato das mensagens. Para enviar, o programa converte o dicionário em JSON e acrescenta uma quebra de linha no final. Para receber, lê uma linha por vez e converte de volta em dicionário. Isso é necessário porque o TCP é um fluxo de bytes, sem fronteira entre mensagens, e a quebra de linha serve de delimitador. |

## Fase 3: O caminho de uma mensagem (o miolo da apresentação)

| # | Arquivo : linha | Função | O que faz |
|---|---|---|---|
| 14 | `app/janela_usuario.py:142-150` | `enviar()` | O programa monta o pacote com o tipo mensagem e o texto, e o envia pelo socket. |
| 15 ⭐ | `app/servidor_chat.py:64-72` | laço em `_atender()` | A thread do usuário lê a mensagem e acrescenta a hora. Em seguida faz duas coisas, nesta ordem: primeiro difunde a mensagem a todos, depois avisa o Espião para inspecioná-la. |
| 16 ⭐ | `app/servidor_chat.py:90-96` | `_difundir()` | O Espião percorre todos os sockets conectados e envia a mensagem a cada um. Tudo isso fica dentro de um Lock, porque várias threads escrevem nos mesmos sockets. |
| 17 | `app/janela_usuario.py:123-132` | `tratar()` | Quando a mensagem chega, o sinal leva o dado à thread da interface, que a desenha na tela. O texto é escapado, para nunca ser interpretado como HTML. |
| 18 ⭐ | `app/janela_espiao.py:120-129` | `inspecionar()` | A mensagem chega aqui por um sinal, que é a ponte entre a thread de rede e a thread da interface do Espião. A função chama o detector. Se ele achar palavra suspeita, a linha é pintada de vermelho e o alerta é entregue ao publicador. |
| 19 ⭐ | `app/detector.py:6-19` | `encontrar()` | O detector procura a palavra inteira, usando uma expressão regular. Por isso "arma" não dispara dentro de "armário". Antes de comparar, ele passa tudo para minúsculas e remove os acentos. |

## Fase 4: Espião → MOM (RPC)

| # | Arquivo : linha | Função | O que faz |
|---|---|---|---|
| 20 | `app/cliente_rpc.py:23-24` | `publicar()` | Esta função só coloca o alerta numa fila local e retorna na hora. A interface nunca espera pela rede. |
| 21 ⭐ | `app/cliente_rpc.py:26-42` | `_trabalhar()` | Uma thread separada consome essa fila. Para cada alerta, ela abre um proxy para o servidor e faz a chamada remota publicar. Se falhar, espera 3 segundos e tenta de novo, sem perder o alerta. |
| 22 | `app/cliente_rpc.py:7-11` | `_ComTimeout` | O cliente RPC tem um limite de 8 segundos de espera, para a chamada não ficar pendurada caso o MOM tenha sumido. |
| 23 ⭐ | `app/servidor_rpc.py:19-22` | `publicar()` | Este é o lado servidor do RPC. Ele recebe o dicionário e chama a função que publica no MOM. Se o RabbitMQ falhar, o erro volta ao Espião como um Fault, e o Espião reenvia o alerta. |

## Fase 5: Armazenamento no MOM (RabbitMQ)

| # | Arquivo : linha | Função | O que faz |
|---|---|---|---|
| 24 ⭐ | `app/mom.py:31-46` | `publicar()` | O servidor abre a conexão com o RabbitMQ, garante que a fila existe e liga a confirmação de entrega, para o broker confirmar que recebeu. Em seguida publica o alerta como mensagem persistente, o que faz o RabbitMQ gravá-la em disco. |
| 25 ⭐ | `app/mom.py:22-28` | `declarar()` | Esta função cria a estrutura do tópico, caso ela ainda não exista: um exchange do tipo topic, que é durável, uma fila durável chamada fila ponto nome, e a ligação entre os dois, chamada binding, com o padrão `alerta.#`. |
| 26 | `app/mom.py:6-8` | constantes | Aqui estão os nomes fixos: o tópico se chama `chat.monitoramento`, a chave usada ao publicar é `alerta.suspeito`, e o padrão usado ao assinar é `alerta.#`. |

O alerta passa por exchange (tópico), routing key e fila, nesta ordem: o
publicador entrega ao **exchange**, o exchange compara a **chave**
`alerta.suspeito` com o padrão `alerta.#` de cada **binding** e copia para as
filas que casam.

## Fase 6: Mediador (Subscriber)

| # | Arquivo : linha | Função | O que faz |
|---|---|---|---|
| 27 | `app/janela_mediador.py:55-65` | `alternar()` | Quando o usuário clica em Assinar tópico, a janela cria o Assinante, passando a ele os sinais da interface, e o inicia como uma thread. |
| 28 ⭐ | `app/assinante.py:19-35` | `run()` | Essa thread conecta ao RabbitMQ, declara a mesma fila e começa a consumir. Se a conexão cair, ela espera 3 segundos e reconecta sozinha. |
| 29 ⭐ | `app/assinante.py:37-52` | `_consumir()` | O RabbitMQ empurra as mensagens para o Mediador. Cada uma é decodificada do JSON e entregue à interface. Só depois disso o Mediador confirma o recebimento, o chamado ack. Sem o ack, a mensagem continua na fila. |
| 30 | `app/janela_mediador.py:75-90` | `mostrar()` | Na thread da interface, esta função insere uma nova linha na tabela, com hora, usuário, palavras e texto, e chama a atenção na barra de tarefas. |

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
