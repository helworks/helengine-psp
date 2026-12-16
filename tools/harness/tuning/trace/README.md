# Comandos do Graphics Engine do PSP

Na pasta `tools/harness/tuning`, aplique `python3 -B trace/apply.py PATH_PPSSPP`
na cópia isolada de f70df399 com Frozen r6 após clocks, antes de compilar.
A aplicação é única. Para ativar a coleta, defina `HELWORKS_PSP_TRACE` com um
caminho Linux absoluto novo dentro de uma reserva privada do Sweet Storage.
Crie a pasta antes de iniciar o processo. Vazio ou ausente desativa a coleta.
Um caminho ocupado ou relativo, erro de escrita ou limite de 512 MiB encerra
o processo com código 2. Cada arquivo corresponde a um processo e contém
dados do jogo.

A captura seleciona o laço lento do GE e desativa a leitura antecipada de
matrizes por hardware para observar os despachos individuais. Isso altera o
agrupamento, o custo no host e potencialmente as estimativas de ciclos.
Faça medições de desempenho em processos separados com captura desativada.

## JSONL

* `start` declara o esquema `helworks.psp.ge.v1`.
* `command` registra o ordinal `n` a partir de 1, o identificador de lista
  reutilizável `list`, endereço `pc` e palavra bruta `op` antes da execução.
  O byte superior de op é o comando. Os demais 24 bits são o argumento.
  Não há cópia dos buffers apontados, texturas, vértices ou pixels.
* `vblank` fecha e descarrega o prefixo observado na entrada do callback
  de vblank. Em ambos os eventos `ticks` lê CoreTiming no instante do
  despacho. Vários comandos podem compartilhar a marca. O prazo de conclusão
  do GE é calculado separadamente pelo emulador.
* `vblank` e `end` trazem totais acumulados de vblanks, commands e draws.
  Draws conta pedidos PRIM, BEZIER e SPLINE (0x04 a 0x06), inclusive os
  descartados depois. Vblanks podem ocorrer sem troca de imagem.
* `end` indica saída normal. Descarte registros `limit` e arquivos sem fim.
  Confira o código de saída e rode `python3 -B trace/validate.py ARQUIVO`.
  O validador exige atividade do GE e de exibição e reconstrói os totais.

Quando o supervisor interromper o processo antes dos destrutores, use
`python3 -B trace/validate.py --partial ARQUIVO`. Identifique o resultado
como parcial. Esse modo devolve os totais do último vblank confirmado,
mesmo se houver `end`. Verifica todas as linhas completas, rejeita `limit`
e tolera uma última linha sem quebra. Compare somente com a amostra de
relógios do mesmo ordinal e instante. A ausência de `end` por si só não
comprova uma parada intencional. Confira o registro do supervisor.

## Teste isolado

Em Bash, indique em TMPDIR uma reserva individual nova do Sweet Storage
no WSL. O teste usa palavras sintéticas e recusa arquivos ocupados.

```bash
g++ -std=c++17 -Wall -Wextra -Werror trace/test_trace.cpp -o "$TMPDIR/trace"
python3 -B trace/test_trace.py "$TMPDIR/trace" "$TMPDIR/ge.jsonl"
python3 -B trace/validate.py "$TMPDIR/ge.jsonl"
```
