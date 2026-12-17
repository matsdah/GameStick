# Pruebas de pc\gamestick.ps1 (PowerShell 5.1). No tocan ningún disco.
# Uso: powershell -NoProfile -ExecutionPolicy Bypass -File pc\tests\test_gamestick_ps1.ps1
$ErrorActionPreference = 'Stop'
$fallas = 0
function Test-Caso($nombre, [scriptblock]$prueba) {
    try {
        if (& $prueba) { Write-Host "OK    $nombre" } else { Write-Host "FALLA $nombre"; $script:fallas++ }
    } catch { Write-Host "FALLA $nombre ($($_.Exception.Message))"; $script:fallas++ }
}

# Simula la consola de esta PC (página de códigos 850), donde PowerShell 5.1 decodifica mal la salida UTF-8
[Console]::OutputEncoding = [Text.Encoding]::GetEncoding(850)
. "$PSScriptRoot\..\gamestick.ps1"

Test-Caso 'ruta con espacios y Ñ llega bien a Ubuntu' {
    (ConvertTo-RutaWsl 'C:\Juegos Retro\Biblioteca Ñ') -ceq '/mnt/c/Juegos Retro/Biblioteca Ñ'
}
Test-Caso 'mensajes de Python con acentos se leen bien' {
    $salida = '[]' | & py "$PSScriptRoot\..\gamestick.py" disco
    "$salida" -like '*encontré*'
}
Test-Caso 'código 2 de Ubuntu se explica con Reinstalar' {
    (Get-MensajeUbuntu 2) -like '*Reinstalar GameStick.bat*'
}
Test-Caso 'código 6 nombra la protección de Defender' {
    (Get-MensajeUbuntu 6) -like '*Acceso controlado a carpetas*'
}
Test-Caso 'código 3 de Ubuntu se explica' {
    (Get-MensajeUbuntu 3) -like '*errores*'
}
Test-Caso 'ajustes fuera de OneDrive' { $Ajustes -eq 'C:\GameStick\ajustes.json' }
Test-Caso 'Actualizar manda actualizar con biblioteca y generado' {
    (Get-AccionUbuntu 'Actualizar' '/b' '/g' '/f.img.gz') -join '|' -ceq 'actualizar|/b|/g'
}
Test-Caso 'Reinstalar manda reinstalar con la imagen de fábrica' {
    (Get-AccionUbuntu 'Reinstalar' '/b' '/g' '/f.img.gz') -join '|' -ceq 'reinstalar|/b|/g|/f.img.gz'
}
Test-Caso 'Reinstalar -SinRespaldo lo pide a Ubuntu' {
    $SinRespaldo = $true
    (Get-AccionUbuntu 'Reinstalar' '/b' '/g' '/f.img.gz') -join '|' -ceq 'reinstalar|/b|/g|/f.img.gz|sin-respaldo'
}
Test-Caso 'código 7 explica que no se borró y cómo seguir' {
    $m = Get-MensajeUbuntu 7
    ($m -like '*no se borró*') -and ($m -like '*-SinRespaldo*')
}
Test-Caso 'código 8 explica que falta espacio' { (Get-MensajeUbuntu 8) -like '*espacio*' }
Test-Caso 'lo generado es la carpeta de CubeGM' {
    (Get-RutaGenerado 'C:\GameStick\biblioteca') -eq 'C:\GameStick\.generado\cubegm'
}
Test-Caso 'ya no usa la imagen de GStickOS' {
    -not (Select-String -Path "$PSScriptRoot\..\gamestick.ps1" -Pattern 'gamestick.img' -SimpleMatch -Quiet)
}
Test-Caso 'Revisar solo lee' { (Get-AccionUbuntu 'Revisar' '/b' '/g') -join '|' -ceq 'revisar' }
Test-Caso 'Fabrica manda grabar con la imagen de fábrica' {
    (Get-AccionUbuntu 'Fabrica' '/b' '/g' '/f.img.gz') -join '|' -ceq 'grabar|/f.img.gz'
}
Test-Caso 'Reparar manda reparar con la biblioteca' { (Get-AccionUbuntu 'Reparar' '/b' '/g') -join '|' -ceq 'reparar|/b' }
Test-Caso 'código 9 manda a Reparar' { (Get-MensajeUbuntu 9) -like '*Reparar GameStick.bat*' }
Test-Caso 'código 10 avisa que no se pudo reparar del todo' { (Get-MensajeUbuntu 10) -like '*no se pudo reparar*' }
Test-Caso 'Probar manda probar' { (Get-AccionUbuntu 'Probar' '/b' '/g') -join '|' -ceq 'probar' }
Test-Caso 'ya no usa wsl --mount (no anda con lectores de tarjetas)' {
    -not (Select-String -Path "$PSScriptRoot\..\gamestick.ps1" -Pattern 'wsl.exe --mount' -SimpleMatch -Quiet)
}
Test-Caso 'no pone la SD fuera de línea (Windows no lo permite en extraíbles)' {
    -not (Select-String -Path "$PSScriptRoot\..\gamestick.ps1" -Pattern '-IsOffline $true' -SimpleMatch -Quiet)
}

function New-ImagenPrueba([string]$ruta, [string]$formato, [int]$ancho = 40, [int]$alto = 20) {
    Add-Type -AssemblyName System.Drawing
    $bmp = New-Object System.Drawing.Bitmap $ancho, $alto
    $g = [System.Drawing.Graphics]::FromImage($bmp); $g.Clear([System.Drawing.Color]::Red); $g.Dispose()
    $bmp.Save($ruta, [System.Drawing.Imaging.ImageFormat]::$formato); $bmp.Dispose()
}
function Get-TamanoPng([string]$ruta) {
    $b = [int[]][IO.File]::ReadAllBytes($ruta)   # en int: con byte, -shl se pasa de 255
    if ($b[0] -ne 0x89 -or $b[1] -ne 0x50) { return 'no es PNG' }
    return '{0}x{1}' -f (($b[16] -shl 24) + ($b[17] -shl 16) + ($b[18] -shl 8) + $b[19]), (($b[20] -shl 24) + ($b[21] -shl 16) + ($b[22] -shl 8) + $b[23])
}
$tmpImg = Join-Path $env:TEMP ("gs-img-" + [guid]::NewGuid())
New-Item -ItemType Directory -Force "$tmpImg\bib\fondo", "$tmpImg\gen" | Out-Null
New-ImagenPrueba "$tmpImg\bib\fondo\consolas.jpg" 'Jpeg' 64 36
New-ImagenPrueba "$tmpImg\bib\fondo\fondo.png" 'Png' 32 18
New-ImagenPrueba "$tmpImg\bib\fondo\fondo.jpg" 'Jpeg' 8 8
Set-Content -Path "$tmpImg\bib\fondo\panel.png" -Value 'esto no es una imagen'
$avisosImg = @(Convert-ImagenesMenu "$tmpImg\bib" "$tmpImg\gen")
Test-Caso 'un fondo en JPG se pasa a PNG para el stick' { (Get-TamanoPng "$tmpImg\gen\fondo\consolas.png") -eq '64x36' }
Test-Caso 'si hay PNG y JPG con el mismo nombre se usa el PNG' { (Get-TamanoPng "$tmpImg\gen\fondo\fondo.png") -eq '32x18' }
Test-Caso 'una imagen rota pasa tal cual (Ubuntu avisa y no toca la SD)' {
    (Test-Path "$tmpImg\gen\fondo\panel.png") -and ($avisosImg -join ' ') -like '*panel*'
}
Remove-Item "$tmpImg\bib\fondo\consolas.jpg"
Convert-ImagenesMenu "$tmpImg\bib" "$tmpImg\gen" | Out-Null
Test-Caso 'si sacás la imagen, deja de pasarse' { -not (Test-Path "$tmpImg\gen\fondo\consolas.png") }
New-Item -ItemType Directory -Force "$tmpImg\bib\iconos" | Out-Null
New-ImagenPrueba "$tmpImg\bib\iconos\PSX.jpg" 'Jpeg' 30 30
New-ImagenPrueba "$tmpImg\bib\iconos\gba.png" 'Png' 20 20
New-ImagenPrueba "$tmpImg\bib\iconos\gba.bmp" 'Bmp' 9 9
New-ImagenPrueba "$tmpImg\bib\iconos\nes.gif" 'Gif' 2400 1200
Set-Content -Path "$tmpImg\bib\iconos\snes.jpg" -Value 'esto no es una imagen'
Set-Content -Path "$tmpImg\bib\iconos\desktop.ini" -Value '[x]'
$avisosIco = @(Convert-ImagenesMenu "$tmpImg\bib" "$tmpImg\gen")
Test-Caso 'un ícono en JPG se pasa a PNG con el nombre en minúsculas' { (Get-TamanoPng "$tmpImg\gen\fondo\iconos\psx.png") -eq '30x30' }
Test-Caso 'si hay PNG y BMP del mismo ícono se usa el PNG' { (Get-TamanoPng "$tmpImg\gen\fondo\iconos\gba.png") -eq '20x20' }
Test-Caso 'un ícono enorme se achica antes de pasarlo' { (Get-TamanoPng "$tmpImg\gen\fondo\iconos\nes.png") -eq '1000x500' }
Test-Caso 'un ícono roto avisa y no se pasa' {
    -not (Test-Path "$tmpImg\gen\fondo\iconos\snes.png") -and ($avisosIco -join ' ') -like '*iconos\snes.jpg*'
}
Test-Caso 'los archivos que no son imágenes se ignoran' { @(Get-ChildItem "$tmpImg\gen\fondo\iconos").Count -eq 3 -and @($avisosIco -like '*iconos*').Count -eq 1 }
function New-WavPrueba([string]$ruta, [int]$hz, [int]$segundos) {
    # WAV mono 16 bits con un tono, para probar el conversor de Windows
    $n = $hz * $segundos; $ms = New-Object IO.MemoryStream; $w = New-Object IO.BinaryWriter $ms
    $w.Write([Text.Encoding]::ASCII.GetBytes('RIFF')); $w.Write([int](36 + 2 * $n)); $w.Write([Text.Encoding]::ASCII.GetBytes('WAVEfmt '))
    $w.Write([int]16); $w.Write([int16]1); $w.Write([int16]1); $w.Write([int]$hz); $w.Write([int](2 * $hz)); $w.Write([int16]2); $w.Write([int16]16)
    $w.Write([Text.Encoding]::ASCII.GetBytes('data')); $w.Write([int](2 * $n))
    for ($k = 0; $k -lt $n; $k++) { $w.Write([int16](8000 * [Math]::Sin($k / 8))) }
    $w.Flush(); [IO.File]::WriteAllBytes($ruta, $ms.ToArray()); $w.Dispose()
}
function Get-FormatoMp3([string]$ruta) {
    # versión, frecuencia y canales del primer cuadro MP3 (salteando la etiqueta ID3)
    $b = [IO.File]::ReadAllBytes($ruta); $i = 0
    if ([Text.Encoding]::ASCII.GetString($b, 0, 3) -eq 'ID3') { $i = 10 + ((($b[6] -band 127) * 2097152) + (($b[7] -band 127) * 16384) + (($b[8] -band 127) * 128) + ($b[9] -band 127)) }
    while ($i + 1 -lt $b.Length -and -not ($b[$i] -eq 255 -and ($b[$i + 1] -band 224) -eq 224)) { $i++ }
    if ($i + 3 -ge $b.Length) { return 'sin cuadros' }
    $version = @{ 3 = 'MPEG1'; 2 = 'MPEG2'; 0 = 'MPEG2.5' }[(($b[$i + 1] -shr 3) -band 3)]
    $hz = (($b[$i + 2] -shr 2) -band 3); $mono = (($b[$i + 3] -shr 6) -eq 3)
    return '{0} hz{1} {2}' -f $version, $hz, $(if ($mono) { 'mono' } else { 'estereo' })
}
New-Item -ItemType Directory -Force "$tmpImg\bib\musica\de fabrica" | Out-Null
$avisosMus = @(Convert-MusicaMenu "$tmpImg\bib" "$tmpImg\gen")
Test-Caso 'sin canción no se arma nada' { -not (Test-Path "$tmpImg\gen\musica\musica.mp3") -and $avisosMus.Count -eq 0 }
New-WavPrueba "$tmpImg\bib\musica\cancion.wav" 44100 2
New-WavPrueba "$tmpImg\bib\musica\de fabrica\otra.wav" 44100 1
$avisosMus = @(Convert-MusicaMenu "$tmpImg\bib" "$tmpImg\gen")
Test-Caso 'la canción se pasa a MP3 MPEG-2 estéreo de 22050 Hz' { (Get-FormatoMp3 "$tmpImg\gen\musica\musica.mp3") -eq 'MPEG2 hz0 estereo' -and $avisosMus.Count -eq 0 }
Set-Content -Path "$tmpImg\bib\musica\zeta.mp3" -Value 'esto no es una canción'
$avisosMus = @(Convert-MusicaMenu "$tmpImg\bib" "$tmpImg\gen")
Test-Caso 'con dos canciones usa la primera y avisa' {
    (Test-Path "$tmpImg\gen\musica\musica.mp3") -and $avisosMus.Count -eq 1 -and $avisosMus[0] -like '*cancion.wav*'
}
Remove-Item "$tmpImg\bib\musica\cancion.wav"
$avisosMus = @(Convert-MusicaMenu "$tmpImg\bib" "$tmpImg\gen")
Test-Caso 'una canción que no se puede convertir avisa y no se pasa' {
    -not (Test-Path "$tmpImg\gen\musica\musica.mp3") -and $avisosMus.Count -eq 1 -and $avisosMus[0] -like '*zeta.mp3*'
}
Remove-Item -Recurse -Force $tmpImg

Write-Host "FALLAS: $fallas"
exit $fallas
