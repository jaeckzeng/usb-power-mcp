$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows') {
    throw 'Packaging requires a GitHub-hosted Windows runner. Push the source and use Windows portable release.'
}
Set-Location $PSScriptRoot
. "$PSScriptRoot/tools/portable_headers.ps1"
$app = 'dist/USB-Power-MCP'
$rt = "$app/runtime"
if (Test-Path $app) { throw 'Move the previous dist/USB-Power-MCP directory first.' }
New-Item -ItemType Directory -Path $rt -Force | Out-Null
Invoke-WebRequest 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' -OutFile dist/python.zip
if ((Get-FileHash dist/python.zip).Hash -ne '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3') { throw 'Unexpected Python runtime checksum' }
Expand-Archive dist/python.zip -DestinationPath $rt -Force
Remove-Item dist/python.zip
# Load the standard library directly. The embedded EXE can fail to import
# encodings from python312.zip even when python.exe passes every test.
[IO.Compression.ZipFile]::ExtractToDirectory((Resolve-Path "$rt/python312.zip").Path, "$PWD/$rt/stdlib")
Remove-Item -LiteralPath "$rt/python312.zip"
@('stdlib','.','win32','win32/lib') | Set-Content "$rt/python312._pth" -Encoding ascii
python -m pip install --only-binary=:all: --no-compile --target $rt -r requirements-desktop.txt
Copy-Item *.py -Destination $rt
Copy-Item config.example.json "$rt/config.json"
Copy-Item README.md,launcher.go -Destination $app
Copy-Item docs -Destination $app -Recurse
Copy-Item "$(go env GOROOT)/LICENSE" "$app/GO-LICENSE.txt"
go build -trimpath -ldflags="-s -w -H=windowsgui" -o "$app/USB-Power-MCP.exe" launcher.go
& "$rt/python.exe" -B -X utf8 tools/embed_icon.py "$app/USB-Power-MCP.exe"
if ($LASTEXITCODE) { throw 'Could not embed taskbar icons.' }
# Include files from docs and any future dependencies in the cleanup.
Remove-PortableHeaders -StagingRoot (Resolve-Path -LiteralPath $app).Path
Push-Location $rt
try {
    ./python.exe -B -X utf8 -c "import wx, wx.adv, serial, service, server"
    ./python.exe -B -X utf8 ../../../tools/test_activity.py
    ./python.exe -B -X utf8 test_protocol.py
    ./python.exe -B -X utf8 test_acl.py
    ./python.exe -B -X utf8 test_access.py
    ./python.exe -B -X utf8 ../docs/clients/test_templates.py
    ./python.exe -B -X utf8 test_stdio.py
} finally { Pop-Location }
Compress-Archive -Path $app -DestinationPath dist/usb-power-mcp-win64.zip -Force

$archive = [IO.Compression.ZipFile]::OpenRead((Resolve-Path dist/usb-power-mcp-win64.zip).Path)
try {
    Assert-PortableArchive -Archive $archive
} finally { $archive.Dispose() }

# Exercise the shipped GUI entry point from a clean extraction, not python.exe.
$qa = Join-Path $env:TEMP ("usb-power-smoke-" + [guid]::NewGuid())
$oldData = $env:LOCALAPPDATA
$process = $null
try {
    $env:LOCALAPPDATA = "$qa/profile"
    [IO.Compression.ZipFile]::ExtractToDirectory((Resolve-Path dist/usb-power-mcp-win64.zip).Path, $qa)
    New-Item -ItemType Directory -Path $env:LOCALAPPDATA | Out-Null
    $process = Start-Process "$qa/USB-Power-MCP/USB-Power-MCP.exe" -PassThru -RedirectStandardError "$qa/stderr.log"
    for ($i = 0; $i -lt 150; $i++) {
        Start-Sleep -Milliseconds 200
        $process.Refresh()
        if ($process.HasExited) {
            throw "EXE exited before showing its window ($($process.ExitCode)). $(Get-Content "$qa/stderr.log" -Raw)"
        }
        if ($process.MainWindowTitle -like 'USB Power MCP v*') { break }
    }
    if ($process.MainWindowTitle -notlike 'USB Power MCP v*') { throw 'Desktop startup timed out.' }
    Write-Host "GUI startup PASS: $($process.MainWindowTitle)"
} finally {
    $env:LOCALAPPDATA = $oldData
    if ($process -and !$process.HasExited) {
        $process.Kill()
        $process.WaitForExit()
    }
    if ((Split-Path $qa -Parent) -eq $env:TEMP.TrimEnd('\') -and (Test-Path -LiteralPath $qa)) {
        Remove-Item -LiteralPath $qa -Recurse -Force
    }
}
