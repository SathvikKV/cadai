$env:PYTHONPATH = ".;" + $env:PYTHONPATH
if (Test-Path ".\venv") {
    .\venv\Scripts\python.exe main.py
} else {
    python main.py
}
