$ErrorActionPreference = 'Stop'
$directory = Join-Path $PSScriptRoot '.local'
$exe = Join-Path $directory 'ollama\ollama.exe'
if (!(Test-Path -LiteralPath $exe)) { throw "Missing standalone Ollama at $exe" }
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_MODELS = Join-Path $directory 'models'
$env:OLLAMA_NUM_PARALLEL = '1'
$env:OLLAMA_MAX_LOADED_MODELS = '1'
$env:OLLAMA_KEEP_ALIVE = '0'
$env:OLLAMA_CONTEXT_LENGTH = '2048'
$env:OLLAMA_NO_CLOUD = '1'
& $exe serve
