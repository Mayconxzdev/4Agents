Param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python=Join-Path $root '.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt -r requirements-dev.txt "pyinstaller>=6,<7"
if($LASTEXITCODE){throw "Falha na instalação de dependências"}
& $python -m PyInstaller --noconfirm --clean --onedir --name PortalSGI --distpath "$root\.release" --workpath "$root\.build" --specpath "$root\.build" --paths "$root" --add-data "$root\templates;templates" --add-data "$root\static;static" --add-data "$root\.tools\tessdata;.tools/tessdata" --collect-all tesserocr --collect-all pypdfium2 --collect-submodules uvicorn --collect-submodules keyring.backends --hidden-import sqlalchemy.dialects.sqlite --hidden-import multipart --hidden-import python_multipart "$root\desktop_main.py"
if($LASTEXITCODE){throw "Falha na compilação"}
