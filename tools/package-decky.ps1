$ErrorActionPreference = "Stop"

$root = Resolve-Path (Join-Path $PSScriptRoot "..")
Push-Location $root
try {
  python tools/package_decky.py
  if ($LASTEXITCODE -ne 0) {
    throw "Python packager failed with exit code $LASTEXITCODE"
  }
  $expectedZip = Join-Path $root "release\game-cheats-deck-v0.1.0.zip"
  if (-not (Test-Path -LiteralPath $expectedZip)) {
    throw "Expected release package was not created: $expectedZip"
  }
}
finally {
  Pop-Location
}
