# PSP Demo Disc staging

The Windows scripts prepare the reviewed Demo Disc menu route to Code Iteration.
A uses gain 3 and B uses gain 5. Both keep the authored PSP settings. The
conversions run sequentially with two logical processors exposed to .NET.
No emulator, image builder or load test is started here.

Run in the PSP repository with a verified private Sweet Storage MCP lease in
`HELWORKS_SWEET_TEMP`. Use fresh `pair` and `managed` destinations under
`builds/helengine-psp/psp/harness`. This requires the engine checkout and
local Demo Disc, the sibling PS1 menu fixture and its published build CLI,
C++ converter and resident Roslyn worker. The PSP builder itself is compiled
from the local sources with the existing offline NuGet cache.

```powershell
$env:TEMP=$env:TMP=$env:TMPDIR=$env:DOTNET_CLI_HOME=$env:HELWORKS_SWEET_TEMP
$p='tools/harness/prepare'
$root = & "$p/new_pair.ps1"
python -B "$p/prepare_pair.py" $root
if ($LASTEXITCODE) { throw 'PSP staging failed' }
python -B "$p/verify.py"
python -B "$p/test_gameplay.py"
```

The managed CLI launches with a restricted search path excluding Docker.
It is expected to reach the native launch boundary with Docker unavailable.
Only the exact staged files and generated core from before that launch are
retained. The scripts check the startup and scene catalog manifests, content
hashes, routed menu payload, generated headers and managed converter profile.
The local stage logs may include private paths. `pair/pair.json` covers
the conversion inputs only. Recheck with `verify.py` without arguments.

Use `with gameplay.Compiler() as compiler`, then call
`compiler.build(index, source_directory)` on a snapshot containing only
`HarnessSceneComponent.cs` and `HarnessState.cs`. Consume the four C++ files
before the context ends. A change to the header contract or runtime
requirements needs a fresh full conversion. All generated files remain
unmodified. The independent native worker handles compilation and packaging.
