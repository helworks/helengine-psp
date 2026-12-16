# PSP · sonda opcional de mídia

O programa homebrew mede chamadas síncronas de arquivo no relógio virtual do PSP. Esta experiência fica fora do ranking e da gravação oficial. A versão PBP usa o cartão e a ISO também exercita um arquivo no volume UMD montado.

## Resultado no host experimental

A versão `68c72152c9406cfe94baf98c42fd63cd4eb14e44a0a6f073a2743ca3b536d214` do PPSSPP produziu os seguintes valores por transferência de 64 KiB. As duas repetições A e B deram as mesmas medianas em processos novos.

| Operação | Imagem | Mediana a 1× | Mediana a 16× |
| --- | --- | ---: | ---: |
| Escrita no cartão | PBP e ISO | 661 µs | 47 µs |
| Leitura do cartão | PBP e ISO | 661 µs | 47 µs |
| Leitura do UMD | ISO | 661 µs | 47 µs |

O ganho observado foi de 14,06×. O host registrou estimativas de 655 e 41 µs por chamada nas operações 1, 2, 4, 8 e 16. O fator divide essa parcela e arredonda para cima. Os intervalos medidos com `sceKernelGetSystemTimeLow` incluem o custo de chamar as funções. As medianas ficaram 6 µs acima da estimativa em ambos os perfis.

## Reprodução

Use uma reserva privada nova do Sweet Storage. No PowerShell, a partir de `helengine-psp`, defina `$Lease` com o caminho recebido. O SDK está em `pspdev/pspdev:latest` local e o empacotador ISO é o bsdtar do Windows com suporte a ISO 9660.

```powershell
./tools/harness/tuning/probe/build.ps1 -Lease $Lease
```

No WSL Ubuntu 24.04, a partir do mesmo repositório, defina `HELWORKS_SWEET_TEMP` com o caminho da reserva em `/mnt/c/sweet-temp/`. É preciso ter o runtime privado e o host de tuning preparados. O ensaio roda apenas com o lançador isolado, sem áudio e sem usar o desktop.

```bash
bash tools/harness/runtime/run.sh -- tools/harness/tuning/probe/run_probe.py
python3 -I -B tools/harness/tuning/probe/verify.py
```

Os dois relatórios e as imagens ficam em `../builds/helengine-psp/psp/harness/tuning/probe`. O verificador lê os arquivos locais e confere hashes do host e das imagens, oito gerações distintas, 16 amostras por operação, atrasos registrados e medianas dos dois perfis.

## O que foi medido

- Cada geração grava 1 MiB em `ms0:/HELWORKS_PROBE.BIN`, fecha, reabre, lê, compara todos os bytes e remove o arquivo no cartão descartável. O padrão de bytes se repete a cada 256 bytes. A comparação detecta corrupção do padrão, mas não detecta todas as permutações de setores idênticos.
- A ISO também lê e compara 1 MiB de `disc0:/PSP_GAME/USRDIR/DATA.BIN`. A sonda lê o relatório do convidado no endereço do símbolo `report` após 120 vblanks. Os intervalos excluem a geração, limpeza e comparação dos buffers.
- Os fatores das transferências medidas mudam juntos. Busca de UMD e capacidades permanecem em 1×. Abertura, fechamento, latência de busca, persistência física e tempo de parede ficam fora das medianas. Não há medição de vazão de um PSP físico nem de carregamento do Demo Disc.
