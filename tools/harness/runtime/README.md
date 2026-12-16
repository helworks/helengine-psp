# PSP · runtime isolado do Demo Disc

A referência é a Timeline PSP de 12/12/2026, com 66 verificações aprovadas.
Confira `docs/codex/platform-resume/psp-timeline/producer/record_timeline.py`
no workspace, linhas 43–84, 384–389, 581–616 e 646–672. O PPSSPPHeadless
é o candidato R6, baseado em f70df399ab com patches 0001–0044 e quatro
mudanças locais de apresentação. O MCP é d1d301c e a bridge é 5f2d890.

## Verificação sem emulação

Na raiz de helengine-psp, no WSL Ubuntu-24.04, defina `HELWORKS_SWEET_TEMP`
com o caminho absoluto da sua reserva privada Sweet Storage, conferida por
`get_lease` e convertida para /mnt/c/sweet-temp. O comando é o seguinte.

```sh
bash tools/harness/runtime/run.sh --check
```

A checagem verifica os dois manifestos, extrai em tmpfs, lista dependências
ELF, carrega SDL3, GLES, EGL e GLEW para resolver símbolos e compila em
memória o wrapper. Não inicia Xvfb, MCP ou PPSSPP. O ensaio separado de
infraestrutura confirmou a conexão X11 privada de 1280 × 720 e o isolamento
de rede. A validação da partida cabe ao consumidor.

## Entradas privadas

* `../builds/helengine-psp/psp/harness/runtime/pinned.tgz` contém os
  executáveis, snapshot do adaptador, bibliotecas específicas e a pasta
  replay com EBOOT, cooked, ELF, símbolos, binding e registro do build.
  Os hashes fixados pela Timeline foram conferidos. Os arquivos em
  `reference/` guardam a implementação anterior com caminhos do servidor.
* `deps.tgz` complementa a instalação com libGLESv2, libxkbcommon e
  libwayland-client. A SDL3 requer símbolos mais recentes inclusive
  usando X11. A biblioteca Wayland veio do pacote PS2 local com SHA-256
  idêntico ao manifesto R6.
* `../builds/helengine-n64/code-runtime-20261216/deps` fornece o Xvfb,
  xkbcomp, glibc e dependências compartilhadas fixadas em `display.sha256`.
  A instalação local fornece Mesa por software. A camada de bibliotecas
  só é montada no namespace privado.

## Contrato do consumidor

Use `bash tools/harness/runtime/run.sh -- caminho/do/ensaio.py argumentos`
somente para o Demo Disc autorizado. O processo Python recebe Xvfb :91,
cookie exclusivo, rede limitada ao loopback, SDL dummy, ALSA desativado e
HOME descartável. Em `$HOME/psp` ficam PPSSPPHeadless e
`replay/output/PSP/GAME/HELENGINE/EBOOT.PBP`. O ensaio escolhe
`EMUCAP_PORT` por geração e guarda os recibos necessários antes de sair.

O launcher exporta `EMUCAP_MCP_BIN`, `EMUCAP_REPO_ROOT`, `EMUCAP_PPSSPP_BIN`,
`EMUCAP_PSP_BRIDGE_BIN`, `EMUCAP_EMU_HOME` e `PSP_CAPTURE_ARGUMENT_LOG`.
O wrapper local substitui a opção software por GLES, exige apresentação
congelada e confere `HELWORKS_PSP_HOST_SHA`. Para tuning, o consumidor deve
verificar independentemente o hash fixado da nova compilação, substituir
só a cópia do executável em tmpfs e atualizar a variável antes de criar o MCP.

Use `launch_plan` com sistema psp e content_path, depois os argumentos do
lançador preferido com `start_frozen=true` e `display=false`. Confira
`/proc/<pid>/exe`, conteúdo e geração. A Timeline confirmou breakpoint de
execução em main, pausa no hit, resume e poll_events. O ELF incorporado
em DATA.PSP do replay confere byte a byte com `replay/elf/embedded.elf`.
Os símbolos incluem PresentCode, CodeGain, HarnessState::Advance e
HarnessSceneComponent::Update. Derive os endereços do ELF de cada build.
A presença dos símbolos no replay não comprova a execução da cena Code.
