# Generates samples\long.wav (~42 s of synthetic speech from scripts\long_sample.txt) with
# Windows' built-in text-to-speech, for timing tests. Not committed (see .gitignore).
# Usage (from the project root):  powershell -NoProfile -File scripts\make_long_sample.ps1
Add-Type -AssemblyName System.Speech
New-Item -ItemType Directory -Force -Path "samples" | Out-Null
$text = Get-Content -Raw -Encoding utf8 "scripts\long_sample.txt"
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$out = Join-Path (Resolve-Path "samples") "long.wav"
$synth.SetOutputToWaveFile($out, $format)
$synth.Speak($text)
$synth.SetOutputToNull()
$synth.Dispose()
Write-Host "wrote $out"
