# Testemunha do programa PSP

A partir do diretório da plataforma, executar os testes em memória com

```powershell
python -B tools/harness/runtime/test_witness.py
```

Para conferir as duas compilações de Code antes do ensaio, definir
`PSP_WITNESS_PAIR` como o caminho absoluto de
`builds/helengine-psp/psp/harness/iteration/native`. O teste adicional
exige os diretórios 00 e 01 com os respectivos EBOOT.PBP e
helengine_psp.elf. A ausência de qualquer um falha a verificação do par.
Sem a variável, só esse teste é pulado.

## Identificação do executável

`embedded` lê DATA.PSP entre as posições 6 e 7 da tabela de offsets do PBP.
O par atual contém o ELF completo, sem criptografia e com símbolos.
O produtor precisa conferir o hash do pacote lançado e o vínculo entre
o pacote e o ELF usado na análise. A função `function` exige ELF32 MIPS
little-endian ET_EXEC, um símbolo exato, bytes de seção executável e um
PT_LOAD que mapeia esses mesmos bytes no endereço do símbolo.
As funções analisadas são MenuComponent::Update, HarnessSceneComponent::Update
e HarnessSceneComponent::PresentCode. O PC de entrada é absoluto, sem
realocação. Um thunk que ajusta o ponteiro da interface não substitui o
símbolo da função completa.

No ELF de Replay em pinned.tgz, Update da cena começa em 0x088f8f54 e mede
704 bytes. O menu não está ligado nessa imagem. Os builds A e B de Code
contêm Update do menu em 0x089202e4 (340 bytes), Update da cena em 0x08985608
(704 bytes) e PresentCode em 0x08985a94 (1.404 bytes). Esses valores
documentam a inspeção. O código resolve novamente os três PCs em cada ELF.

## Parada e observação

`Witness.arm` exige uma geração congelada, drena eventos e registra um
breakpoint exec no PC absoluto em main. `step` solicita um vblank. Uma
interrupção precisa ser atribuída a native_halt e produzir um único
breakpoint_hit de razão cpu.breakpoint com o ID e endereço esperados.
Os registradores do evento precisam coincidir com get_state, incluindo
cpu.pc e cpu.a0. O argumento A0 identifica o receptor da função.
A leitura cobre todas as instruções da função e precisa coincidir com o
ELF antes da chamada ao observador. No modo relative_menu, o quadro da
primeira parada do menu é a origem dos registros.

Em `reference/emucap/src/ppsspp_bridge/debug.rs`, dropped inclui
notificações espontâneas como cpu.resume. O diário conserva esse valor.
A testemunha conta apenas os eventos de breakpoint. A ausência do evento
explícito impede a identificação. A limpeza usa o ID registrado, inclusive
na falha. Após a parada, solicita outro passo apenas se completed foi zero.
O teste de ponte `step_frame_preserves_breakpoint_preemption_as_interrupted_partial_result`
e o patch 0030 descrevem essa resposta. O precedente do PSP Timeline
usou resume na sua parada. No diário privado de sondagem ucode1/A1, o
passo de F47 parou com completed=0, reason=native_halt, PC 0x089202e4 e
A0 0x08b464b0. O evento cpu.breakpoint e a leitura de 340 bytes em main
no offset 0x1202e4 confirmam a entrada do menu. Essa sondagem não atesta
o roteiro Code inteiro. Não há fallback automático para resume.

## Memória e cálculo

Os endereços permanecem absolutos entre 0x08800000 e 0x0a000000 exclusivo.
O transporte em pspsession.py subtrai a base de main uma vez. A verificação
dos getters aceita as instruções observadas na imagem de Replay e no kit
de Code com otimização dos getters comuns.

| Leitura | Caminho em bytes |
| --- | --- |
| Tempo do menu | menu + 8 → Core + 448, double convertido para microssegundos |
| Cenário | componente + 40, valor 6 para Code |
| Contador | componente + 68 → HarnessState + 4, uint32 |
| Texto superior | componente + 80 → TextComponent + 64 |
| Resultado | componente + 84 → TextComponent + 64 |

O texto gerenciado contém ponteiro, comprimento e indicador de nulo em
+24. A leitura exige ASCII e NUL final sem NUL interno. O produtor compara
os textos com o ganho e com o resultado derivado do contador. `validate_gain`
confere os getters, a palavra CodeGain e a sequência de PresentCode que
lê Tick, desloca uma ou duas casas, soma o Tick original e adiciona 1.
O produtor deve reler tanto a palavra quanto as instruções no convidado.
A coincidência dos bytes e do HUD não mede a fidelidade gráfica do host.
