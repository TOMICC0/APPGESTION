$ErrorActionPreference = 'Stop'
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw 'Instala Python 3.12 antes de compilar.'
}
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name Proyecto-App --collect-all customtkinter --add-data "assets;assets" app.py
if ($LASTEXITCODE -ne 0) {
    throw 'No se pudo compilar Proyecto-App.exe.'
}
Write-Host 'Ejecutable: dist\Proyecto-App.exe'
