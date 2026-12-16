# PPSSPPHeadless ajustado

Defina `HELWORKS_SSH_TARGET` com o destino de leitura no formato `usuario@servidor` ou com um alias SSH. A variável é obrigatória para obter os arquivos e dispensada em `--offline`. O servidor deve ter os caminhos de compilação indicados em setup.py.

Na raiz de helengine-psp, execute `python -B tools/harness/tuning/build/setup.py $Lease` em uma reserva Sweet Storage vazia, com Python 3.11+, Docker Linux e acesso SSH de leitura ao servidor de build. O setup traz os fontes do PPSSPP, os seis arquivos alterados para o candidato r6 da Timeline, o cache CMake e os prefixos nativos de SDL3, X11, Zlib e PNG. A imagem Docker identificada pelo digest fica em cache local. Para repetir na mesma reserva use `--offline`.

O contêiner de compilação usa duas CPUs, rede desativada, UID 1000 e diretórios privados em tmpfs. Restrinja o uso aos insumos confiáveis do servidor. A verificação confere o candidato de referência, as seis sobreposições e SDL3. A receita aplica memória, mídia, relógios e captura GE sobre os fontes de trabalho. O CMake recompila o alvo PPSSPPHeadless, com o cache preexistente e o caminho Linux original. A receita não executa o emulador nem garante igualdade binária entre máquinas.

Os produtos ficam em `builds/helengine-psp/psp/harness/tuning/host`. Confira o hash de PPSSPPHeadless em identity.json, os insumos em patches.sha256 e a lista ELF em dependencies.txt. O hash reference_patchset identifica o conjunto original do adaptador. As mudanças da Timeline e os módulos de tuning são adicionais. O link de Lua emitiu o mesmo aviso de uso de tmpnam observado no build r6.
