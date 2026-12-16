# PSP Demo Disc harness

A qualificação Code usa quatro inicializações independentes A1, A2, B1 e B2 do PPSSPP. A capturadora lê o framebuffer de 480 × 272 do jogo pelo MCP. O processo roda em WSL privado com áudio desligado. Somente a prévia de desenvolvimento usa restauração e escrita de memória.

## Reproduzir

1. Prepare o par como em [prepare](prepare/README.md). Gere o kit e as duas builds de [iteration](iteration/README.md). Mantenha o conteúdo de [disc](disc/README.md) ao lado de cada EBOOT.
2. Confira o [runtime](runtime/README.md) fixado. Use uma reserva ativa de Sweet Storage. No Windows aponte HELWORKS_SWEET_TEMP, TMP, TEMP e TMPDIR para ela. No WSL use o caminho absoluto sob /mnt/c/sweet-temp. Execute na raiz do checkout. Cada sessão precisa de um nome ainda não utilizado.
3. Para gravar a prova use a receita de [proof](proof/README.md). O diretório de saída da captura deve estar livre. Preserve as gravações anteriores, a política e os recibos. As medidas de hardware ficam em [tuning/trials](tuning/trials/README.md).

~~~powershell
py -3.11 -B tools/harness/iteration/replay.py --run loop1 A B A B
py -3.11 -B tools/harness/iteration/compare_cold.py loop1 controls1
py -3.11 -B tools/harness/iteration/compare_cold.py loop1 controls1 --offline
~~~

Use --stdin com --run para emitir uma edição por linha no mesmo processo. Cada linha aceita A, B, position, minus, double, gain-7 ou o diretório dos dois fontes C#. A sessão mantém Roslyn e o compilador nativo residentes. Ela compila o módulo e religa o ELF a cada edição. Mudanças na interface exigem outro kit. Só os dois pacotes exatos da prova podem reutilizar o checkpoint na entrada da cena. O validador exige que as diferenças se limitem à instrução MIPS em 0x08985ac8 e à constante em 0x08a72adc, quatro bytes cada. Outra versão compatível com a interface segue por uma partida fria. A prévia pressupõe que a cena, o formato do HUD e o roteiro de entrada permaneçam válidos.

## Evidência de 16/12/2026

- psp-code-20261216-r1 passou em 43/43 verificações. Cada clipe parte do menu no quadro 47, entra em Update no 83 e termina no 187. A imagem mostra a atualização 103 com resultados 310 e 516. A memória já contém a 104 com 313 e 521. São 560 quadros no vídeo de 60 fps.
- [Medições locais](iteration/measurements.json) cobrem 27 amostras em três sessões. A comparação com seis imagens distintas de programa em partidas independentes inclui PC, 35 registradores na entrada e na observação, tick, ganho, resultado e SHA-256 do RGB. O PPSSPP mantém o contador do host após load. O caminho lógico volta a 83 e observa o quadro lógico 87. O controle inicializa o pacote inteiro, sem load nem escrita.
- Na série de 12 alternâncias a preparação levou 20,25 s e a primeira execução 16,43 s. Depois a mediana da edição ao EBOOT foi 2,50 s e ao resultado 3,71 s, com máximo de 6,11 s. A série mista inclui quatro partidas frias adicionais e registrou mediana de 10,52 s. Havia outros builds em paralelo.
- Os ajustes experimentais de [CPU e GE](tuning/clocks/README.md), [RAM](tuning/ram/README.md), [UMD e Memory Stick](tuning/media/README.md) e [tracer](tuning/trace/README.md) usam um host separado do oficial. A sonda mediu a espera de leitura de Memory Stick. Em oito execuções separadas, a [sonda de mídia](tuning/probe/README.md) confirmou leitura e escrita em Memory Stick e leitura de UMD. Por bloco de 64 KiB, a mediana no relógio virtual passou de 661 para 47 µs de 1× a 16×. Busca e capacidade ficaram em 1×. A janela de RAM da ponte permanece em 24 MiB.
