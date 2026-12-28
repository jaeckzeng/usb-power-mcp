$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/portable_headers.ps1"
$root = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ("usb-test-" + [guid]::NewGuid()))
$files = @('runtime/deps/sample.h', 'docs/UPPER.H', 'runtime/keep.pyd', 'docs/readme.md')
try {
    foreach ($file in $files) {
        New-Item -Path (Join-Path $root.FullName $file) -ItemType File -Force | Out-Null
    }
    Remove-PortableHeaders $root.FullName
    foreach ($file in $files) {
        if ((Test-Path -LiteralPath (Join-Path $root.FullName $file)) -ne ($file -notlike '*.h')) {
            throw "Incorrect staging result for $file"
        }
    }
} finally {
    foreach ($file in $files) {
        $path = Join-Path $root.FullName $file
        if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path }
    }
    foreach ($folder in 'runtime/deps','runtime','docs') {
        [IO.Directory]::Delete((Join-Path $root.FullName $folder))
    }
    [IO.Directory]::Delete($root.FullName)
}

$buffer = [IO.MemoryStream]::new()
$zip = [IO.Compression.ZipArchive]::new($buffer, [IO.Compression.ZipArchiveMode]::Update)
try {
    $zip.CreateEntry('app/runtime/module.pyd') | Out-Null
    Assert-PortableArchive $zip
    foreach ($name in 'app/runtime/test.h','app/docs/test.H') {
        $entry = $zip.CreateEntry($name)
        try {
            Assert-PortableArchive $zip
            throw "Accepted forbidden file $name"
        } catch {
            if ($_.Exception.Message -ne "Unexpected headers in ZIP: $name") { throw }
        }
        $entry.Delete()
    }
} finally {
    $zip.Dispose()
    $buffer.Dispose()
}
Write-Host 'Portable header checks PASS'
