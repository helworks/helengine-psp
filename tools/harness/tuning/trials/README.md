# Replay em PPSSPPHeadless

Em WSL Ubuntu 24.04, partindo de helengine-psp, use uma reserva própria de Sweet Storage indicada por HELWORKS_SWEET_TEMP em /mnt/c/sweet-temp. O launcher usa tmpfs privado, Xvfb isolado e áudio desativado. Requer os arquivos fixados do runtime e o host de tuning verificado com `python3 -B tools/harness/tuning/build/verify.py`.

```bash
bash tools/harness/runtime/run.sh -- tools/harness/tuning/trials/run.py stock cpu gpu both ram32 ram76 ram93 ram128 io4 io16
python3 -B tools/harness/tuning/trials/review.py ../builds/helengine-psp/psp/harness/tuning/trials
```

Cada partida começa congelada no quadro zero. A opção `--repeat B` repete a segunda observação dos perfis selecionados. O encerramento pelo MCP pode interromper a gravação do rodapé GE. A revisão considera os 121 intervalos completos até o último VBlank e confere os ciclos recalculados, as palavras de RAM, a amostragem de mídia e os hashes dos registros. A saída completa está em summary.json junto aos ensaios em builds.

## Medições de 16/12/2026

Host 68c72152c9406cfe94baf98c42fd63cd4eb14e44a0a6f073a2743ca3b536d214 e EBOOT da Replay da cápsula original. Os 20 lançamentos aceitos têm identificadores distintos. Em cada par coincidiram todos os contadores resumidos e os três hashes RGB em F31, F61 e F121. Um lançamento adicional de gpuB terminou com registro de parada inconsistente e foi substituído por nova partida após verificar a saída de ambos os processos.

| Perfil | Primeiro draw | Comandos GE | Draws | Ticks CPU | Ticks GE | Abertura e leitura iniciais MS em µs |
|---|---:|---:|---:|---:|---:|---:|
| stock e ram32/76/93/128 | 7 | 23956 | 1600 | 256145565 | 1798408 | 10000 e 100 |
| cpu | 2 | 27511 | 1840 | 35574616 | 2070028 | 10000 e 100 |
| gpu | 7 | 23956 | 1600 | 256145565 | 224801 | 10000 e 100 |
| both | 2 | 27511 | 1840 | 35574616 | 258753 | 10000 e 100 |
| io4 | 7 | 24430 | 1632 | 259928826 | 1834624 | 2500 e 25 |
| io16 | 7 | 24430 | 1632 | 259928783 | 1834624 | 625 e 7 |

Stock usa interpretador, trace, RAM de 64 MiB, CPU e GE em 100%. As variantes cpu e gpu selecionam 800% individualmente e both em conjunto. O custo GE é o contabilizado pelo emulador. Os tempos HLE amostrados medem espera programada. Não houve amostra de UMD ou escrita em Memory Stick. O teste nativo restaurou uma palavra por página de 4 KiB nas quatro vistas de cada tamanho. A ponte main só permite os primeiros 24 MiB de usuário. A palavra em 0x09FFFFFC foi lida e o acesso em 0x0BFFFFFC foi recusado nos tamanhos maiores. A alocação pelo jogo acima dessa janela segue sem prova. Esses perfis são experimentais, fora do ranking.
