# Contexto do projeto (para retomar em outra sessão)

Registro de 08/12/2026. Confira o código antes de confiar em detalhes: ele pode
ter mudado. Instalação, execução, arquitetura e mapa do código estão no
[README](../README.md) e não são repetidos aqui.

## O enunciado

Projeto Final de Programação Paralela e Distribuída, IFCE, 2026.2,
Prof. Cidcley T. de Souza. Trabalho individual.

Requisitos:
- Usuários conversam entre si por **sockets**.
- Um usuário especial, o **Espião**, intermedeia e monitora todas as mensagens.
- Mensagem com palavra "suspeita" gera notificação para um **MOM**; a
  comunicação Espião → MOM é por **RMI/RPC**.
- As notificações são depositadas em um **tópico** do MOM, instalado em
  **máquina remota**.
- Um **Mediador** assina o tópico (publish/subscribe) e mostra cada notificação.
- As mensagens do chat aparecem na tela de cada usuário.
- As palavras suspeitas são indicadas na interface do Espião.

Avaliação: UI (10), Sockets (10), RMI/RPC (10), armazenamento no MOM (10),
explicação do código (30).

Entrega: **09/12, até 13h**, por email para cidcleyppd@gmail.com, assunto
"Projeto Final", com link do GitHub ou do Google Drive (códigos compactados em
um arquivo). Exige apresentação presencial. O enunciado pede também, em negrito,
um executável "se a linguagem de programação permitir".

## Decisões

Pedidas pelo aluno:
- Usar **Qt for Python (PySide6)**.
- **Não gerar executável.** Chegou a ser feito com PyInstaller e foi removido a
  pedido. O aluno foi avisado de que o enunciado o pede. Para refazer:
  `pyinstaller --onefile main.py`; no executável, a tela inicial precisa chamar
  `sys.executable [papel]` (sem `sys.argv[0]`) e definir
  `PYINSTALLER_RESET_ENVIRONMENT=1` antes de abrir o novo processo.

Escolhidas pelo Claude na implementação:
- RabbitMQ real via Docker como MOM, em vez de um MOM próprio.
- XML-RPC (biblioteca padrão) como RPC, em um servidor ao lado do RabbitMQ.
- `socket` + `threading` em vez de `QTcpSocket`, para a comunicação ficar
  explícita na explicação.

## Ambiente usado

Linux, Python 3.12.3, `.venv` na raiz com PySide6 6.12.1 e pika 1.5.1, Docker
29.8.0 (snap) com Compose, imagem `rabbitmq:4-management` já baixada, sessão
Wayland (`libxcb-cursor0` não instalada).

## Como testar

Na raiz do projeto, com um terminal para o servidor RPC:

```sh
docker compose up -d
docker compose logs -f rabbitmq   # esperar "Server startup complete"
.venv/bin/python main.py mom      # outro terminal, deixar aberto
.venv/bin/python dados/teste_e2e.py
```

O teste usa as portas 5000, 5672 e 8000, e **apaga os alertas pendentes** em
`fila.mediador`.

## Problema já encontrado

Rodar `docker compose exec rabbitmq ...` enquanto o RabbitMQ ainda está
iniciando cria o `.erlang.cookie` com o dono errado, e o broker não sobe
(`.erlang.cookie: eacces`). Solução: `docker compose down -v` (apaga os dados do
MOM) e subir de novo, esperando pelo log.

## Situação em 08/12/2026

Verificado em uma única máquina: chat entre dois usuários, nome repetido
recusado, palavra nova no Espião, alerta por RPC, notificação no Mediador,
alerta guardado com o Mediador fechado e mantido após reiniciar o MOM, parar e
reiniciar o servidor do chat.

Ainda não verificado:
- Execução em duas máquinas (MOM remoto).
- Clique nos botões da tela inicial.

Pendências do aluno:
- Enviar o email de entrega.
- Preparar a explicação do código (foi oferecido um treino de perguntas e
  respostas).

Git: um commit ("first commit") enviado para
`github.com/Leonardbrito/projeto_final_ppd`; a pasta `dados/` foi criada depois.
