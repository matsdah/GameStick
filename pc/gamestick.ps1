<#
GameStick: actualiza o reinstala la SD del stick desde la biblioteca de la PC.
  -Modo Actualizar   copia juegos/portadas/ajustes a la SD y respalda partidas en la PC
  -Modo Reinstalar   respalda partidas, graba el sistema en la SD (borra todo) y restaura todo
  -Simular           solo genera y muestra qué disco usaría; no toca la SD
#>
param(
    [ValidateSet('Actualizar', 'Reinstalar')][string]$Modo = 'Actualizar',
    [switch]$Simular,
    [switch]$Elevado
)

# wsl.exe (wslpath) y Python escriben UTF-8: sin esto PowerShell 5.1 los lee con la página 850 y rompe acentos.
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false

$Raiz = Split-Path $PSScriptRoot -Parent
$Distro = 'Ubuntu'
$Ajustes = 'C:\GameStick\ajustes.json'
$ImagenWin = 'C:\GameStick\imagen\gamestick.img'
$ImagenWsl = '/root/gs/gamestick.img'

function Write-Paso($texto) { Write-Host "`n== $texto" -ForegroundColor Cyan }

function Get-MensajeUbuntu([int]$codigo) {
    switch ($codigo) {
        2 { 'Esta SD no tiene el sistema del GameStick (o su instalación quedó a medias). Si se formateó o es nueva, usá "Reinstalar GameStick.bat".' }
        3 { 'La SD tiene errores que no se pudieron reparar solos. Usá "Reinstalar GameStick.bat" (tus partidas se respaldan antes).' }
        default { "Falló un paso en Ubuntu (código $codigo). Revisá los mensajes de arriba." }
    }
}

function Invoke-Wsl {
    # Ejecuta un comando como root en Ubuntu sin pasar por un shell (los argumentos llegan tal cual).
    & wsl.exe -d $Distro -u root -e @args | Out-Host
    if ($LASTEXITCODE -ne 0) { throw (Get-MensajeUbuntu $LASTEXITCODE) }
}

function ConvertTo-RutaWsl($ruta) {
    $r = "$(& wsl.exe -d $Distro -u root -e wslpath -a ($ruta -replace '\\', '/'))".Trim()
    if ($LASTEXITCODE -ne 0 -or -not $r) { throw "No pude convertir la ruta $ruta para Ubuntu." }
    return $r
}

function Test-Administrador {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return ([Security.Principal.WindowsPrincipal]$id).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-DescripcionVolumenes($disco) {
    $vols = @(Get-Partition -DiskNumber $disco.Number -ErrorAction SilentlyContinue | Get-Volume -ErrorAction SilentlyContinue |
        Where-Object { $_.FileSystem })
    if (-not $vols) { return 'Windows no ve archivos en este disco (normal en la SD del GameStick).' }
    return ($vols | ForEach-Object {
            $usado = [math]::Round(($_.Size - $_.SizeRemaining) / 1GB, 1)
            "unidad $($_.DriveLetter): '$($_.FileSystemLabel)' $($_.FileSystem), $usado GB usados"
        }) -join '; '
}

function Invoke-GameStick {
    $disco = $null
    $conectado = $false
    $ruta = $null
    try {
        Set-Location $Raiz

        Write-Paso 'Generando la lista, las portadas y la configuración'
        & py "$Raiz\pc\gamestick.py" generar --ajustes $Ajustes | Out-Host
        $sinJuegos = ($LASTEXITCODE -eq 4)
        if ($LASTEXITCODE -ne 0 -and -not $sinJuegos) { throw 'Revisá el mensaje de arriba y volvé a intentar.' }

        Write-Paso 'Buscando la SD'
        $json = Get-Disk | Select-Object Number, @{ n = 'BusType'; e = { "$($_.BusType)" } }, Size, IsBoot, IsSystem | ConvertTo-Json
        $salida = $json | & py "$Raiz\pc\gamestick.py" disco
        if ($LASTEXITCODE -ne 0) { throw "$salida" }
        $disco = Get-Disk -Number ([int]"$salida".Trim())
        $gb = [math]::Round($disco.Size / 1GB, 1)
        Write-Host "SD: disco $($disco.Number), $($disco.FriendlyName), $gb GB"

        if ($Simular) {
            Write-Host "`nSimulación: no se tocó la SD." -ForegroundColor Yellow
            return 0
        }

        if (-not (Test-Administrador)) {
            Write-Host 'Hace falta permiso de administrador: se abre otra ventana para seguir.'
            $argumentos = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Modo $Modo -Elevado"
            Start-Process powershell.exe -Verb RunAs -ArgumentList $argumentos
            return 0
        }

        if ($sinJuegos -and $Modo -eq 'Actualizar') {
            Write-Host "`nLa biblioteca no tiene juegos: si seguís, se BORRAN todos los juegos de la SD." -ForegroundColor Yellow
            if ((Read-Host 'Escribí SI para continuar') -cne 'SI') { throw 'Cancelado: no se tocó la SD.' }
        }

        if ($Modo -eq 'Reinstalar') {
            Write-Host "`nATENCIÓN: se va a BORRAR TODO el disco $($disco.Number) ($($disco.FriendlyName), $gb GB)" -ForegroundColor Red
            Write-Host "Contenido según Windows: $(Get-DescripcionVolumenes $disco)"
            Write-Host 'Antes de borrar se respaldan en la PC las partidas que tenga la SD. Tu biblioteca no se toca.'
            if ((Read-Host 'Escribí SI para continuar') -cne 'SI') { throw 'Cancelado: no se tocó la SD.' }
        }

        $config = Get-Content $Ajustes -Raw -Encoding UTF8 | ConvertFrom-Json
        $biblioteca = $config.biblioteca
        $generado = Join-Path (Split-Path $biblioteca -Parent) '.generado\sistema'
        $bibWsl = ConvertTo-RutaWsl $biblioteca
        $genWsl = ConvertTo-RutaWsl $generado
        $scripts = ConvertTo-RutaWsl "$Raiz\imagen"

        Write-Paso 'Conectando la SD a Ubuntu'
        $ruta = "\\.\PHYSICALDRIVE$($disco.Number)"
        & wsl.exe --unmount $ruta 2>&1 | Out-Null   # por si quedó conectada de una vez anterior
        $conectado = $true
        & wsl.exe --mount $ruta --bare | Out-Host
        if ($LASTEXITCODE -ne 0) { throw 'Windows no pudo pasarle la SD a Ubuntu. Cerrá las ventanas del Explorador y volvé a intentar.' }
        Start-Sleep -Seconds 2
        $candidatos = @(& wsl.exe -d $Distro -u root -e lsblk -b -d -n -o NAME,SIZE |
            ForEach-Object { $c = -split $_; if ($c.Count -eq 2 -and [int64]$c[1] -eq $disco.Size) { "/dev/$($c[0])" } })
        if ($candidatos.Count -ne 1) { throw "No pude identificar la SD dentro de Ubuntu ($($candidatos.Count) candidatos)." }
        $dispositivo = $candidatos[0]
        Write-Host "La SD es $dispositivo en Ubuntu."

        if ($Modo -eq 'Reinstalar') {
            Write-Paso 'Respaldando las partidas que haya en la SD'
            Invoke-Wsl bash "$scripts/respaldar.sh" $dispositivo $bibWsl
            Write-Paso 'Grabando el sistema (unos minutos)'
            & wsl.exe -d $Distro -u root -e test -f $ImagenWsl | Out-Host
            if ($LASTEXITCODE -ne 0) {
                if (-not (Test-Path $ImagenWin)) { throw "Falta la imagen $ImagenWin." }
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

        Write-Paso 'Desconectando la SD de Ubuntu'
        & wsl.exe --unmount $ruta | Out-Host
        $desconectado = ($LASTEXITCODE -eq 0)
        $conectado = $false
        if (-not $desconectado) { throw 'Se copió todo, pero no pude desconectar la SD de Ubuntu. Reiniciá la PC antes de sacarla.' }
        Write-Host "`nListo. Ya podés sacar la SD y ponerla en el stick." -ForegroundColor Green
        return 0
    }
    catch {
        Write-Host "`nERROR: $($_.Exception.Message)" -ForegroundColor Red
        return 1
    }
    finally {
        if ($conectado -and $ruta) { & wsl.exe --unmount $ruta 2>&1 | Out-Null }
        if ($Elevado) { Read-Host "`nPresioná Enter para cerrar" | Out-Null }
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    exit (Invoke-GameStick)
}
