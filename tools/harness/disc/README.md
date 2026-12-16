# Prévia do Demo Disc no PSP

O PSP usa a estrutura de aplicativo homebrew. O `PspAppLayoutWriter` publica o `EBOOT.PBP` ao lado de `cooked/`, e o `PspAppRootPathResolver` procura os dados a partir da pasta do executável. Transfira os dois juntos para executar a cena. A ISO é dispensável. O ELF separado serve à inspeção de símbolos.

Os caminhos abaixo partem da pasta do repositório PSP. Após preparar os arquivos e compilar as variantes A e B, execute com Python 3.11 em PowerShell. Cada pasta nativa deve conter o PBP e o ELF de sua compilação. A pasta `cooked` não pode já existir na saída.

```powershell
$base = "../builds/helengine-psp/psp/harness"
$a = "$base/iteration/native/00"
$b = "$base/iteration/native/01"
python -B tools/harness/disc/package.py "$a/EBOOT.PBP" $a --elf "$a/helengine_psp.elf" --content "$base/pair/A/staged-content"
python -B tools/harness/disc/package.py "$b/EBOOT.PBP" $b --elf "$b/helengine_psp.elf" --content "$base/pair/B/staged-content"
python -B tools/harness/disc/test_disc.py $env:HELWORKS_SWEET_TEMP "$a/EBOOT.PBP"
```

O teste usa o caminho absoluto de uma reserva privada do Sweet Storage e verifica cópia, montagem na própria pasta e rejeição de seção, assinatura ou conteúdo inválido.

Para uma edição somente de código, chame `preview(pbp, folder)` com objetos `Path`. A função valida o PBP, copia o conteúdo de A e devolve o caminho do EBOOT. Se o PBP já estiver na pasta de destino, ele permanece intacto. Para outro conteúdo, informe `content=` na chamada.

`verify(image, elf)` compara os segmentos carregáveis MIPS e o ponto de entrada com o ELF, confere o arquivo DATA.PSP separado quando presente e compara todos os arquivos de conteúdo com o preparo da variante. Também aceita `content=`. O relatório inclui os hashes do PBP, ELF, payload e conjunto de arquivos. A verificação não executa o jogo.
