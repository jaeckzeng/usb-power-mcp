$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:GOCACHE = Join-Path $PSScriptRoot 'build/go-cache'
go build -trimpath -ldflags="-s -w -H=windowsgui" -o USB-Power-MCP.exe launcher.go
if ($LASTEXITCODE) { throw 'Launcher build failed' }
& ./runtime/python.exe -B -X utf8 tools/embed_icon.py USB-Power-MCP.exe
if ($LASTEXITCODE) { throw 'Icon embedding failed' }
& ./runtime/python.exe -B tools/compile_local.py
if ($LASTEXITCODE) { throw 'Desktop compilation failed' }
