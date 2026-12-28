# Only operate on the staging tree, never the developer's source or runtime.
function Remove-PortableHeaders {
    param([Parameter(Mandatory)][string]$StagingRoot)
    $headers = @(Get-ChildItem -LiteralPath $StagingRoot -Recurse -Force -File -ErrorAction Stop |
        Where-Object { $_.Name -ilike '*.h' })
    foreach ($header in $headers) {
        Remove-Item -LiteralPath $header.FullName -Force -ErrorAction Stop
    }
    Write-Host "Removed $($headers.Count) staged development headers."
}

function Assert-PortableArchive {
    param([Parameter(Mandatory)][System.IO.Compression.ZipArchive]$Archive)
    $headers = @($Archive.Entries | Where-Object { $_.FullName -ilike '*.h' })
    if ($headers.Count) {
        throw "Unexpected headers in ZIP: $($headers.FullName -join ', ')"
    }
}
