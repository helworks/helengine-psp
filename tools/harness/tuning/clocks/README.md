# Orçamento de instruções e de ciclos do GE

Na pasta `tools/harness/tuning`, execute `python3 -B clocks/apply.py PATH_PPSSPP`
sobre uma cópia isolada de f70df399 com o overlay Frozen r6 antes de compilar
o headless Linux. O instalador verifica os pontos de cobrança antes de gravar
e recusa a reaplicação. Use um processo por amostra, sem reiniciar o jogo,
trocar o núcleo da CPU, usar o depurador passo a passo ou restaurar estados.

Defina `HELWORKS_PSP_CPU` e `HELWORKS_PSP_GPU` em percentuais inteiros de
100 a 8000, sem sinal, espaços ou zeros iniciais. Um valor inválido, inclusive
vazio, encerra o processo com código 2. Uma variável ausente vale 100.
Quando ambas estão ausentes o núcleo selecionado e as cobranças seguem nativos.
Qualquer perfil explícito seleciona o intérprete MIPS no headless.
Compare com **100/100 explícito**, mantendo o mesmo backend, pacing,
configuração de relógio e trace desligado.

* A CPU cobra as estimativas do intérprete nos laços rápido e verificado,
  incluindo o débito extra de SkipLikely. Mantém os custos diretos de HLE,
  funções substituídas, espera e eventos. O relógio nativo de scePower pode
  variar conforme o jogo e iLockedCPUSpeed. Fixar MHz altera a base temporal
  e a frequência em Hz usa int de 32 bits, insuficiente para 80 × 222 MHz.
* O GE cobra os 13 acréscimos a cyclesExecuted em GPUCommon, GPUCommonHW
  e SoftGpu, incluindo custos estimados de comandos, vértices, preenchimento
  e transferências. A espera por trabalho já lançado permanece intacta.
  O ajuste afeta os prazos virtuais de sincronização e interrupções. A
  rasterização real do host e o ritmo de vblank ficam fora do ajuste.

No stderr, `HELWORKS_PSP_CLOCKS start` registra o perfil. Em cada vblank,
`HELWORKS_PSP_CLOCKS vblank` registra o ordinal `n` a partir de 1, a marca
`ticks` de CoreTiming e descarrega os totais acumulados. Em saída normal,
`end` também fornece `cpu_base`, `cpu_ticks`, `gpu_base` e `gpu_ticks`.
Para cada orçamento, ticks = floor(base × 100 / percentual), com resto
acumulado entre cobranças. Verifique bases positivas. Se o supervisor interromper o processo
sem fechamento, use o último vblank completo e indique que a medição é parcial.
Ao cruzar com um trace, confira o mesmo ordinal e a mesma marca de tempo. O ganho de FPS depende do jogo e do host. O intérprete pode
custar mais tempo real, especialmente a 8000%.

## Teste isolado

Em Bash, aponte TMPDIR para sua reserva individual do Sweet Storage no WSL.

```bash
g++ -std=c++17 -Wall -Wextra -Werror clocks/test_clocks.cpp -o "$TMPDIR/clocks"
python3 -B clocks/test_clocks.py "$TMPDIR/clocks"
```

O teste usa débitos sintéticos e verifica a aritmética e as variáveis.
