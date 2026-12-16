param([Parameter(Mandatory)][string]$Lease)
$ErrorActionPreference = "Stop"
$work = (Resolve-Path -LiteralPath $Lease).Path
if ((Split-Path $work) -ne 'C:\sweet-temp') { throw 'Use a private Sweet Storage lease' }
$output = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../../../../builds/helengine-psp/psp/harness/tuning/probe'))
docker.exe run --network none --rm --read-only --entrypoint sh -e TMPDIR=/work -v "${PSScriptRoot}:/src:ro" -v "${work}:/work" pspdev/pspdev:latest /src/compile.sh
if ($LASTEXITCODE) { throw 'PSP compilation failed' }
$root = Join-Path $work 'iso'
New-Item -Type Directory "$root/PSP_GAME/SYSDIR","$root/PSP_GAME/USRDIR" | Out-Null
Copy-Item "$work/disc/media.elf" "$root/PSP_GAME/SYSDIR/EBOOT.BIN"
Copy-Item "$work/disc/PARAM.SFO" "$root/PSP_GAME/PARAM.SFO"
[IO.File]::WriteAllText("$root/UMD_DATA.BIN", 'HELW-00001|0000000000000000|0001|G')
$payload = New-Object byte[] 1048576
for ($i = 0; $i -lt 256; $i++) { $payload[$i] = ($i * 29 + 7) -band 255 }
for ($i = 256; $i -lt $payload.Length; $i *= 2) { [Array]::Copy($payload, 0, $payload, $i, $i) }
[IO.File]::WriteAllBytes("$root/PSP_GAME/USRDIR/DATA.BIN", $payload)
tar.exe -cf "$work/disc.iso" --format iso9660 -C $root UMD_DATA.BIN PSP_GAME
if ($LASTEXITCODE) { throw 'ISO assembly failed' }
New-Item -Type Directory $output -Force | Out-Null
Copy-Item "$work/card/EBOOT.PBP","$work/disc.iso" $output
foreach ($mode in 'card','disc') { Copy-Item "$work/$mode/address" "$output/$mode.addr" }
