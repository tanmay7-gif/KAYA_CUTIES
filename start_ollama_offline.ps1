# Launches Ollama in strict offline, CPU-optimized mode for this laptop
$env:OLLAMA_NO_CLOUD = "1"
$env:OLLAMA_VULKAN = "0"
$env:OLLAMA_NUM_PARALLEL = "1"
$env:OLLAMA_MAX_LOADED_MODELS = "1"
$env:OLLAMA_KEEP_ALIVE = "-1"

Write-Host "Starting Ollama offline on 127.0.0.1:11434 (OLLAMA_NO_CLOUD=1, OLLAMA_VULKAN=0)..."
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" serve
