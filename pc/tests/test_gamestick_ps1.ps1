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
Test-Caso 'Probar manda probar' { (Get-AccionUbuntu 'Probar' '/b' '/g') -join '|' -ceq 'probar' }
Test-Caso 'ya no usa wsl --mount (no anda con lectores de tarjetas)' {
    -not (Select-String -Path "$PSScriptRoot\..\gamestick.ps1" -Pattern 'wsl.exe --mount' -SimpleMatch -Quiet)
}
Test-Caso 'no pone la SD fuera de línea (Windows no lo permite en extraíbles)' {
    -not (Select-String -Path "$PSScriptRoot\..\gamestick.ps1" -Pattern '-IsOffline $true' -SimpleMatch -Quiet)
}

Write-Host "FALLAS: $fallas"
exit $fallas
