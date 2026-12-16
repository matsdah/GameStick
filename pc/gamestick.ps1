<#
GameStick: actualiza o reinstala la SD del stick desde la biblioteca de la PC.
  -Modo Actualizar   copia juegos/portadas/ajustes a la SD y respalda partidas en la PC
  -Modo Reinstalar   graba el sistema en la SD (borra todo) y después restaura todo
  -Simular           solo genera y muestra qué disco usaría; no toca la SD
#>
param(
    [ValidateSet('Actualizar', 'Reinstalar')][string]$Modo = 'Actualizar',
    [switch]$Simular,
    [switch]$Elevado
)

$ErrorActionPreference = 'Stop'
$Raiz = Split-Path $PSScriptRoot -Parent
$Distro = 'Ubuntu'
$ImagenWin = 'C:\GameStick\imagen\gamestick.img'
$ImagenWsl = '/root/gs/gamestick.img'

function Write-Paso($texto) { Write-Host "`n== $texto" -ForegroundColor Cyan }
function Stop-ConError($texto) { throw $texto }

function Invoke-Wsl {
    # Ejecuta un comando como root en Ubuntu sin pasar por un shell (los argumentos llegan tal cual).
    & wsl.exe -d $Distro -u root -e @args
    if ($LASTEXITCODE -ne 0) { Stop-ConError "Falló en Ubuntu: $($args -join ' ') (código $LASTEXITCODE)" }
}

function ConvertTo-RutaWsl($ruta) {
    $r = (& wsl.exe -d $Distro -u root -e wslpath -a ($ruta -replace '\\', '/')).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $r) { Stop-ConError "No pude convertir la ruta $ruta para Ubuntu." }
    return $r
}

function Test-Administrador {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return ([Security.Principal.WindowsPrincipal]$id).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

$disco = $null
$conectado = $false
$codigo = 0
try {
    Set-Location $Raiz

    Write-Paso 'Generando la lista, las portadas y la configuración'
    & py "$Raiz\pc\gamestick.py" generar
    if ($LASTEXITCODE -ne 0) { Stop-ConError 'Revisá el mensaje de arriba y volvé a intentar.' }

    Write-Paso 'Buscando la SD'
    $json = Get-Disk | Select-Object Number, @{ n = 'BusType'; e = { "$($_.BusType)" } }, Size | ConvertTo-Json
    $salida = $json | & py "$Raiz\pc\gamestick.py" disco
    if ($LASTEXITCODE -ne 0) { Stop-ConError "$salida" }
    $disco = Get-Disk -Number ([int]"$salida".Trim())
    $gb = [math]::Round($disco.Size / 1GB, 1)
    Write-Host "SD: disco $($disco.Number), $($disco.FriendlyName), $gb GB"

    if ($Simular) {
        Write-Host "`nSimulación: no se tocó la SD." -ForegroundColor Yellow
        return
    }

    if (-not (Test-Administrador)) {
        Write-Host 'Hace falta permiso de administrador: se abre otra ventana para seguir.'
        $argumentos = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Modo $Modo -Elevado"
        Start-Process powershell.exe -Verb RunAs -ArgumentList $argumentos
        return
    }

    if ($Modo -eq 'Reinstalar') {
        Write-Host "`nATENCIÓN: se va a BORRAR TODO el disco $($disco.Number) ($($disco.FriendlyName), $gb GB)" -ForegroundColor Red
        Write-Host 'y se va a grabar el sistema del GameStick. Tu biblioteca de la PC no se toca.'
        if ((Read-Host 'Escribí SI para continuar') -cne 'SI') { Stop-ConError 'Cancelado: no se tocó la SD.' }
    }

    $ajustes = Get-Content "$Raiz\pc\ajustes.local.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    $biblioteca = $ajustes.biblioteca
    $generado = Join-Path (Split-Path $biblioteca -Parent) '.generado\sistema'
    $bibWsl = ConvertTo-RutaWsl $biblioteca
    $genWsl = ConvertTo-RutaWsl $generado
    $scripts = ConvertTo-RutaWsl "$Raiz\imagen"

    Write-Paso 'Conectando la SD a Ubuntu'
    & wsl.exe --mount "\\.\PHYSICALDRIVE$($disco.Number)" --bare
    if ($LASTEXITCODE -ne 0) { Stop-ConError 'Windows no pudo pasarle la SD a Ubuntu (wsl --mount).' }
    $conectado = $true
    Start-Sleep -Seconds 2
    $candidatos = @(& wsl.exe -d $Distro -u root -e lsblk -b -d -n -o NAME,SIZE |
        ForEach-Object { $c = -split $_; if ($c.Count -eq 2 -and [int64]$c[1] -eq $disco.Size) { "/dev/$($c[0])" } })
    if ($candidatos.Count -ne 1) { Stop-ConError "No pude identificar la SD dentro de Ubuntu ($($candidatos.Count) candidatos)." }
    $dispositivo = $candidatos[0]
    Write-Host "La SD es $dispositivo en Ubuntu."

    if ($Modo -eq 'Reinstalar') {
        Write-Paso 'Grabando el sistema (unos minutos)'
        & wsl.exe -d $Distro -u root -e test -f $ImagenWsl
        if ($LASTEXITCODE -ne 0) {
            if (-not (Test-Path $ImagenWin)) { Stop-ConError "Falta la imagen $ImagenWin." }
            Invoke-Wsl mkdir -p /root/gs
            Invoke-Wsl cp (ConvertTo-RutaWsl $ImagenWin) $ImagenWsl
        }
        Invoke-Wsl bash "$scripts/instalar.sh" $dispositivo $ImagenWsl
        Write-Paso 'Copiando la biblioteca y restaurando partidas'
        Invoke-Wsl bash "$scripts/sincronizar.sh" $dispositivo $bibWsl $genWsl --restaurar
    } else {
        Write-Paso 'Copiando la biblioteca a la SD'
        Invoke-Wsl bash "$scripts/sincronizar.sh" $dispositivo $bibWsl $genWsl
    }

    Write-Host "`nListo. Ya podés sacar la SD y ponerla en el stick." -ForegroundColor Green
}
catch {
    Write-Host "`nERROR: $($_.Exception.Message)" -ForegroundColor Red
    $codigo = 1
}
finally {
    if ($conectado) {
        & wsl.exe --unmount "\\.\PHYSICALDRIVE$($disco.Number)" | Out-Null
    }
    if ($Elevado) { Read-Host "`nPresioná Enter para cerrar" | Out-Null }
}
exit $codigo
