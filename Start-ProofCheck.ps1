$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$localPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$workspacePython = Join-Path $PSScriptRoot '..\..\work\proofcheck-venv\Scripts\python.exe'
if (Test-Path -LiteralPath $localPython) {
    & $localPython -m streamlit run app.py
} elseif (Test-Path -LiteralPath $workspacePython) {
    & $workspacePython -m streamlit run app.py
} else {
    Write-Output 'First follow the installation steps in README.md, then run this launcher again.'
}
