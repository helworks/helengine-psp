# Memória do PSP

O seletor `HELWORKS_PSP_RAM` vale por processo. Ausente, mantém as decisões do modelo, PARAM.SFO e plugins. Valores explícitos aceitos são 32, 64, 76, 93 e 128 MiB. A opção de 32 escolhe FAT e as demais escolhem Slim. Com a variável presente, o limite da partição de usuário passa ao fim da RAM. Os 8 MiB abaixo de 0x08800000 ficam fora dessa partição. Programas que reservam a RAM alta por conta própria podem entrar em conflito com o heap ampliado.

O mapeador original divide a RAM em três regiões de até 31 MiB. O perfil experimental de 128 MiB estende somente a última região para 66 MiB no Linux x86-64 e termina em 0x10000000 exclusivo. A inicialização grava uma palavra por página de 4 KiB, verifica as quatro vistas, restaura o conteúdo e emite HELWORKS_PSP_RAM com o tamanho do mapeamento e da partição de usuário. A ponte main do candidato medido expõe 24 MiB de usuário. O teste nativo cobre o mapa maior, mas não demonstra alocação pelo jogo além dessa janela. Use partidas frias e não restaure estados de outros tamanhos.

O teste `bash /tuning/ram/test.sh` usa a mesma imagem Docker do build com a pasta tuning montada em /tuning, tmpfs privado e rede desativada. Exercita os cinco tamanhos com mmap e memfd, compara a memória restaurada e verifica a detecção de um espelho desconectado e a rejeição de valores inválidos.
