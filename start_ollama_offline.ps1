# Launches Ollama in strict offline, CPU-optimized mode
$env:OLLAMA_NO_CLOUD = "1"
$env:OLLAMA_VULKAN = "0"
$env:OLLAMA_NUM_PARALLEL = "1"
$env:OLLAMA_MAX_LOADED_MODELS = "1"
$env:OLLAMA_KEEP_ALIVE = "-1"

$ollamaCmd = Get-Command ollama -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
if (-not $ollamaCmd) {
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe",
        "$env:ProgramFiles\Ollama\ollama.exe"
    )
    $ollamaCmd = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}

if (-not $ollamaCmd) {
    Write-Error "Ollama executable not found. Install Ollama first (https://ollama.com)."
    exit 1
}

Write-Host "Starting Ollama offline on 127.0.0.1:11434 using $ollamaCmd"
& $ollamaCmd serve
