# PSP · prova Code do Demo Disc

A revisão roda em Python 3.11+ no Windows, com Pillow, FFmpeg, FFprobe e
Node. O revisor lê os módulos de projeção de `helworks.github.io/tools`
sem alterar o site. Use uma reserva privada do Sweet Storage conferida com
`get_lease`. Defina `HELWORKS_SWEET_TEMP`, `TMP`, `TEMP` e `TMPDIR` com o
caminho absoluto da reserva na sessão do PowerShell.

## Critérios anteriores à coleta

A partir de `helengine-psp`, execute
`python -B tools/harness/proof/pins.py` e compare a saída com
`policy-v1.json`. A política fixa o par em
`../builds/helengine-psp/psp/harness/pair`, os EBOOTs e ELFs em
`iteration/native/{00,01}`, o roteiro e as oito identidades de execução.
O cálculo dispensa os resultados das partidas. Mudanças de artefato ou rota
exigem nova revisão dos critérios.

* Cada diário começa em F0 com `pre_first_instruction` e RTC fixo. O
  primeiro menu é armado no passo 1. A parada em F47 define o zero da
  janela. A sequência inclui todos os 140 passos de F48 a F187, inclusive a
  transição entre cenas. Os botões persistem até a mudança seguinte.
  O comando `a` é enviado nos intervalos relativos 6–10 e 24–28. O
  breakpoint da cena é armado no passo 20.
* O revisor usa o mesmo `record.drive` e `witness` do produtor com um
  leitor de diário sem processo. Cada consulta exige método, parâmetros,
  ordem e resposta compatíveis. O código MIPS lido em cada parada deve
  coincidir com o ELF embutido em DATA.PSP. A memória `main` usa
  deslocamentos relativos a 0x08800000. Os eventos preservam endereços
  virtuais. O ganho é verificado pelo valor ligado e pelas instruções.
* Cada PNG 480 × 272 é validado pelo tamanho, SHA-256 e hash do RGB
  decodificado. A leitura adicional de F187 confirma estabilidade e não
  cria uma amostra extra. A1/A2 e B1/B2 precisam repetir a sequência
  integral, com mudança de imagem e resultado entre as versões.
* Os recibos incluem as recusas do servidor Code e a releitura do
  resultado na geração congelada. O texto público identifica o valor
  em memória. Caso a imagem mostre outra atualização, use
  `--endpoint-review ARQUIVO` nas duas chamadas com a transcrição
  humana privada. O JSON contém `runId`, `frame` relativo e `images`,
  com uma entrada por partida contendo `pngSha256`, `updates` e
  `result`. O revisor vincula os hashes aos últimos PNGs. A leitura
  visual dos números fica a cargo de quem faz a transcrição.

## Validação e projeção

```powershell
python -B tools/harness/proof/test_proof.py
$h = '../builds/helengine-psp/psp/harness'
python -B tools/harness/proof/psp_proof.py build "$h/proof" "$h/public"
python -B tools/harness/proof/psp_proof.py review "$h/proof" "$h/public"
```

O teste usa quatro diários sintéticos em uma pasta da reserva e verifica
adulterações, a projeção e a revisão sem emulador. A saída privada fica em
`proof/bundle`. O master RGB é sem perdas. Os dois clipes locais de até
2.000.000 bytes mantêm 560 amostras a 60 fps, sem áudio, sobreposições
ou cortes dentro da janela. O comando `review` recalcula os encodes,
tempos, documentos e hashes sem alterar os pacotes. Nenhum desses comandos
publica arquivos.
