# Mídia do PPSSPP r6

Aplique com `python3 -B apply.py PATH_PPSSPP` em uma cópia da árvore congelada antes de compilar o núcleo. O instalador verifica as três unidades e aceita reaplicação. Para conferir apenas as âncoras, use `python3 -B test_apply.py PATH_PPSSPP`.

Defina os valores antes de iniciar o processo. Cada campo aceita um inteiro decimal de 1 a 16 sem zeros à esquerda. O padrão é 1. Entrada inválida produz aviso e mantém o fator 1 naquele campo.

| Variável | Efeito sobre a simulação |
| --- | --- |
| HELWORKS_PSP_UMD_READ | Divide a espera estimada de leitura em volumes UMD. |
| HELWORKS_PSP_UMD_SEEK | Divide as esperas de abertura, busca bruta, busca por setor e salto longo no leitor ISO. |
| HELWORKS_PSP_MS_READ | Divide a espera de leitura e abertura nos volumes CARD. |
| HELWORKS_PSP_MS_WRITE | Divide a espera de escrita nos volumes CARD. |
| HELWORKS_PSP_UMD_CAPACITY | Amplia o intervalo de endereçamento de arquivos ISO em múltiplos de 4 GiB. |
| HELWORKS_PSP_MS_CAPACITY | Multiplica a capacidade configurada e a base das consultas de capacidade via devctl. |

## Alcance

Quando a variável correspondente está definida, inclusive em 1×, o núcleo registra em stderr amostras `HELWORKS_PSP_MEDIA` nas chamadas 1, 2, 4, 8 e seguintes potências de dois por processo e operação. Os campos `operation`, `calls`, `before_us`, `after_us` e `factor` descrevem a estimativa daquela chamada. Aberturas usam as categorias `ms_open` e `umd_open`, separadas de `ms_read`, `ms_write`, `umd_read` e `umd_seek`. Sem variável de velocidade, não há amostragem. As estimativas são anteriores a eventuais substituições pelo leitor ou ao tempo de espera real do host.

As esperas positivas arredondam para cima em microssegundos. Os caminhos síncrono e assíncrono passam pelas mesmas funções de leitura e escrita. O perfil respeita a classificação UMD/CARD do núcleo. O diretório de homebrew hospedado em `host0:` também usa CARD no r6. Flash e console mantêm o tempo original. A espera real pela operação do host continua existindo. Em modo realista o leitor ISO pode substituir a estimativa por uma espera de busca. Aberturas com erro e APIs com temporização própria podem seguir outros caminhos. O perfil não modifica os bytes transferidos nem grava no UMD.

A extensão UMD usa o setor inicial de 32 bits e calcula o endereço de leitura em 64 bits para arquivos ISO. Com fator maior que 1, a abertura recusa imagens cujo tamanho descompactado exceda a faixa escolhida, até 64 GiB. O fator 1 conserva o comportamento original. O tamanho reportado acompanha a imagem real, sem criar setores. Continuam valendo os limites por arquivo, posição de busca e formato do contêiner. Não há ampliação automática de PBP.

A extensão do Memory Stick afeta a estimativa de espaço livre para saves. Preserva a opção de compatibilidade de cartão pequeno e os limites de espaço real quando consultados pelo núcleo. Os dois devctl de capacidade mantêm a base própria de 1,5 GiB e a reserva de 5% do r6. A extensão rejeita tamanhos acima de 4.294.967.295 setores de 512 bytes com aviso e capacidade zero. Não provisiona armazenamento físico.

## Testes

Compile `test_media.cpp` como C++17 com asserções habilitadas em uma reserva privada Sweet Storage. Execute uma vez sem as seis variáveis e uma segunda com os valores 2, 4, 8, 16, 3 e 5 na ordem da tabela. O teste provoca avisos para entradas inválidas e excesso de capacidade. Verifica a matemática e os limites dos campos. Não mede vazão, compatibilidade de jogos ou desempenho do host.
