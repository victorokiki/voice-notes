# Generates synthetic speech test fixtures with Windows' built-in text-to-speech
# (System.Speech / SAPI). No human voice is recorded. Output: 16 kHz, 16-bit, mono WAV.
# Usage (from the project root):  powershell -NoProfile -File scripts\make_fixtures.ps1
param([string]$OutDir = "tests\fixtures")

Add-Type -AssemblyName System.Speech
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$sentences = [ordered]@{
    "fox"     = "The quick brown fox jumps over the lazy dog."
    "grocery" = "Remember to buy milk, eggs, and bread on the way home from work."
    "meeting" = "The meeting with the design team is moved to Thursday at three o'clock."
}

$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)

foreach ($key in $sentences.Keys) {
    $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $synth.Rate = 0
    $path = Join-Path (Resolve-Path $OutDir) "$key.wav"
    $synth.SetOutputToWaveFile($path, $format)
    $synth.Speak($sentences[$key])
    $synth.SetOutputToNull()
    $synth.Dispose()
    Set-Content -Path (Join-Path $OutDir "$key.txt") -Value $sentences[$key] -Encoding utf8 -NoNewline
    Write-Host "wrote $path"
}
