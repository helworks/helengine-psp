# PSP native gameplay iteration

Use Windows Python 3.11, Docker and the local PSPDEV image pinned by digest in psp_native.py. The worker uses the image offline with a read-only root, up to two CPUs and private temporary storage. Request a private Sweet Storage directory, check its lease with get_lease and point HELWORKS_SWEET_TEMP, TEMP, TMP and TMPDIR to it. Run these commands from the repository root after staging the Demo Disc CLI pair with the prepare harness.

~~~powershell
py -3.11 -B tools/harness/iteration/psp_native.py --prepare A B
py -3.11 -B tools/harness/iteration/test_psp_native.py
py -3.11 -B tools/harness/iteration/psp_native.py --managed --rom-only A B A
~~~

The first command retains a fixed object kit and two unstripped development builds in the sibling builds/helengine-psp/psp/harness/iteration folder. The native/00 and native/01 folders contain EBOOT.PBP, its DATA.PSP payload and the symbol-bearing helengine_psp.elf. Place the corresponding cooked content beside EBOOT.PBP when staging a game. Runtime launches and emulator validation are independent of these commands.

Native A always publishes to slot 00 and B always publishes to 01. Build both before using the managed CLI. Its A and B runs compare the complete PBP against those native references.

## Resident worker

~~~python
with psp_native.Compiler(rom_only=True) as compiler:
    folder = compiler.build(index, emitted)
    package = folder / psp_native.PBP
    symbols = folder / psp_native.ELF
~~~

Supply the directory containing the HarnessSceneComponent and HarnessState cpp/hpp pairs from gameplay.Compiler. Consume the products before the next call reuses the same slot. The default full mode also exports the duplicate DATA.PSP. Only files in the current receipt belong to that build. The managed CLI accepts directories containing the two edited C# sources and checks the four generated files against the CLI whenever the input is A or B. It retains results in iteration/managed.

## Build choices

The worker reads platform sources and libraries from CMakeLists.txt, preserves the generated unity include order within each translation unit and keeps runtime startup, profiling and SDK import fixups enabled. Platform and engine objects use -Os. The gameplay unit includes both mutable sources and the generated component deserializer. It uses -O0 with a precompiled header and is compiled and relinked on every edit. No generated source is rewritten. The default SDK link retains the PSP import tables required by psp-fixup-imports. The SDK packages the full ELF with MEMSIZE 1 and APP_VER 01.00.

Before reuse, the worker checks the kit digest and all fixed compilation inputs. Run --prepare again after any change to those inputs. The loop supports edits that preserve the gameplay interface. SHA-256 hashes cover the four inputs, the PBP and its ELF payload across the Docker boundary. The timing excludes converter and worker startup, cooked content packaging and emulator activity.
