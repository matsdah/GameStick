<#
GameStick: actualiza o reinstala la SD del stick (sistema de fábrica CubeGM) desde la biblioteca de la PC.
  -Modo Actualizar   deja en el menú solo los juegos de la biblioteca (con portadas) y respalda partidas en la PC
  -Modo Reinstalar   respalda partidas, graba el sistema de fábrica (borra todo), pone la biblioteca y devuelve las partidas
  -Modo Reparar      respalda partidas y tablas en la PC, rescata partidas dañadas y repara el sistema de archivos de la SD
  -Modo Revisar      solo lee la SD a través de Ubuntu e informa tamaño, si tiene el sistema y cuántos juegos
  -Modo Probar       BORRA la SD y mide su capacidad real (detecta tarjetas falsificadas)
  -Modo Fabrica      BORRA la SD y graba el sistema de fábrica del stick (CubeGM, placa HCSEMI)
  -Simular           solo genera y muestra qué disco usaría; no toca la SD
  -SinRespaldo       (con Reinstalar) reinstala aunque no se puedan leer las partidas de la SD

Windows no puede pasarle el lector de tarjetas a Ubuntu (ni con wsl --mount ni con usbipd),
así que Windows abre la SD y se la presta a Ubuntu por NBD (pc\prestar_disco.py).
#>
param(
    [ValidateSet('Actualizar', 'Reinstalar', 'Revisar', 'Reparar', 'Probar', 'Fabrica')][string]$Modo = 'Actualizar',
    [switch]$Simular,
    [switch]$SinRespaldo,
    [switch]$Elevado
)

# wsl.exe (wslpath) y Python escriben UTF-8: sin esto PowerShell 5.1 los lee con la página 850 y rompe acentos.
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false

$Raiz = Split-Path $PSScriptRoot -Parent
$Distro = 'Ubuntu'
$Ajustes = 'C:\GameStick\ajustes.json'
$Puerto = 10811
$FabricaWin = 'C:\GameStick\respaldo\segam-16gb\SEGAM_066_EM-V1.00-2024-04-18.img.gz'

function Write-Paso($texto) { Write-Host "`n== $texto" -ForegroundColor Cyan }

function Get-MensajeUbuntu([int]$codigo) {
    switch ($codigo) {
        7 { 'No se borró la SD: tiene el sistema del stick, pero no pude leer sus partidas para respaldarlas. Si igual querés reinstalar (se pierden las partidas que estén solo en la SD; las que ya están en la PC vuelven), corré: "Reinstalar GameStick.bat" -SinRespaldo' }
        8 { 'Tus juegos no entran en la SD: falta espacio (el detalle está arriba). No se borró nada: sacá algunos juegos de la biblioteca y volvé a intentar.' }
        2 { 'Esta SD no tiene el sistema de fábrica del stick (CubeGM). Si se formateó o es nueva, usá "Reinstalar GameStick.bat".' }
        6 { 'Windows no dejó escribir en la SD (el motivo está arriba, en "No pude escribir..."). La tarjeta no se tocó. Si dice "Acceso denegado", revisá que python.exe esté permitido en el Acceso controlado a carpetas de Seguridad de Windows.' }
        5 { 'La SD es falsificada o está dañada: tiene menos capacidad real de la que dice. No la uses para el GameStick.' }
        3 { 'No se pudo abrir la SD: tiene errores. Usá "Reinstalar GameStick.bat" (tus partidas en la PC se devuelven a la SD).' }
        9 { 'La SD tiene un error en su sistema de archivos (lo más común: el stick se apagó mientras guardaba una partida). No se cambió nada en la SD y las demás partidas quedaron respaldadas en la PC. Corré "Reparar GameStick.bat" y después volvé a actualizar.' }
        10 { 'No se pudo reparar del todo la SD (el detalle está arriba). Tus partidas que se podían leer quedaron en la PC. Si sigue fallando, usá "Reinstalar GameStick.bat".' }
        default { "Falló un paso en Ubuntu (código $codigo). Revisá los mensajes de arriba." }
    }
}

function Get-AccionUbuntu([string]$modo, [string]$bibWsl, [string]$genWsl, [string]$fabricaWsl) {
    # Argumentos para imagen/con_sd.sh después del puerto.
    switch ($modo) {
        'Reinstalar' {
            $accion = @('reinstalar', $bibWsl, $genWsl, $fabricaWsl)
            if ($SinRespaldo) { $accion += 'sin-respaldo' }
            return $accion
        }
        'Revisar' { return @('revisar') }
        'Reparar' { return @('reparar', $bibWsl) }
        'Probar' { return @('probar') }
        'Fabrica' { return @('grabar', $fabricaWsl) }
        default { return @('actualizar', $bibWsl, $genWsl) }
    }
}

function Get-RutaGenerado([string]$biblioteca) {
    # Igual que gamestick.py: ruta_generado()
    return Join-Path (Split-Path $biblioteca -Parent) '.generado\cubegm'
}

function ConvertTo-Png([string]$origen, [string]$destino, [int]$maximo = 0) {
    # Guarda la imagen como PNG; con $maximo, la achica (sin deformar) si algún lado lo supera.
    # Devuelve $false si no se pudo abrir.
    try {
        $img = [System.Drawing.Image]::FromFile($origen)
        try {
            $escala = 1.0
            if ($maximo -gt 0) { $escala = [Math]::Min(1.0, $maximo / [Math]::Max($img.Width, $img.Height)) }
            $ancho = [Math]::Max(1, [int][Math]::Round($img.Width * $escala))
            $alto = [Math]::Max(1, [int][Math]::Round($img.Height * $escala))
            $bmp = New-Object System.Drawing.Bitmap $ancho, $alto
            try {
                $g = [System.Drawing.Graphics]::FromImage($bmp)
                try {
                    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
                    $g.DrawImage($img, 0, 0, $ancho, $alto)
                } finally { $g.Dispose() }
                $bmp.Save($destino, [System.Drawing.Imaging.ImageFormat]::Png)
            } finally { $bmp.Dispose() }
        } finally { $img.Dispose() }
        return $true
    } catch {
        return $false
    }
}

function Convert-ImagenesMenu([string]$biblioteca, [string]$generado) {
    # Las imágenes del menú (fondo, panel, consolas) pueden ser PNG, JPG, BMP o GIF: se pasan a PNG en
    # <generado>\fondo, que es lo que lee Ubuntu. Si una no se puede abrir, pasa tal cual y Ubuntu avisa
    # sin tocar la SD. Los íconos (<biblioteca>\iconos\<consola>.*) van a <generado>\fondo\iconos, con el
    # nombre en minúsculas y achicados si son enormes; el que no se puede abrir no se pasa (queda el de
    # siempre). Devuelve los avisos.
    Add-Type -AssemblyName System.Drawing
    $salida = Join-Path $generado 'fondo'
    if (Test-Path -LiteralPath $salida) { Remove-Item -LiteralPath $salida -Recurse -Force }
    New-Item -ItemType Directory -Force $salida | Out-Null
    $avisos = @()
    foreach ($nombre in 'fondo', 'panel', 'consolas') {
        $origen = $null
        foreach ($ext in 'png', 'jpg', 'jpeg', 'bmp', 'gif') {
            $ruta = Join-Path $biblioteca "fondo\$nombre.$ext"
            if (Test-Path -LiteralPath $ruta) { $origen = $ruta; break }
        }
        if (-not $origen) { continue }
        $destino = Join-Path $salida "$nombre.png"
        if (-not (ConvertTo-Png $origen $destino)) {
            Copy-Item -LiteralPath $origen $destino
            $avisos += "No se pudo abrir la imagen fondo\$(Split-Path $origen -Leaf): ese fondo queda como estaba."
        }
    }
    $carpetaIconos = Join-Path $biblioteca 'iconos'
    if (Test-Path -LiteralPath $carpetaIconos) {
        $salidaIconos = Join-Path $salida 'iconos'
        New-Item -ItemType Directory -Force $salidaIconos | Out-Null
        $extensiones = @('.png', '.jpg', '.jpeg', '.bmp', '.gif')
        $porConsola = Get-ChildItem -LiteralPath $carpetaIconos -File |
            Where-Object { $extensiones -contains $_.Extension.ToLower() } |
            Sort-Object { [array]::IndexOf($extensiones, $_.Extension.ToLower()) } |
            Group-Object { $_.BaseName.ToLower() }
        foreach ($grupo in $porConsola) {
            $origen = $grupo.Group[0]
            if (-not (ConvertTo-Png $origen.FullName (Join-Path $salidaIconos "$($grupo.Name).png") 1000)) {
                $avisos += "No se pudo abrir la imagen iconos\$($origen.Name): ese ícono queda como estaba."
            }
        }
    }
    return $avisos
}

function Convert-MusicaMenu([string]$biblioteca, [string]$generado) {
    # La canción de <biblioteca>\musica (MP3, M4A, WMA, WAV...) se pasa con el conversor de audio de
    # Windows (Media Foundation) a WAV PCM 16 bits estéreo 22050 Hz en <generado>\musica\musica.wav, que es
    # lo que el menú toca; Ubuntu le saca la cabecera y la corta. Si hay varias se usa la primera por
    # nombre. Si no se puede convertir, no se pasa nada (el menú queda sin música). Devuelve los avisos.
    $salida = Join-Path $generado 'musica'
    if (Test-Path -LiteralPath $salida) { Remove-Item -LiteralPath $salida -Recurse -Force }
    $carpeta = Join-Path $biblioteca 'musica'
    if (-not (Test-Path -LiteralPath $carpeta)) { return @() }
    $extensiones = @('.mp3', '.m4a', '.aac', '.wma', '.wav', '.flac')
    $canciones = @(Get-ChildItem -LiteralPath $carpeta -File | Where-Object { $extensiones -contains $_.Extension.ToLower() } |
        Sort-Object Name)
    if ($canciones.Count -eq 0) { return @() }
    $avisos = @()
    $cancion = $canciones[0]
    if ($canciones.Count -gt 1) {
        $avisos += "Hay $($canciones.Count) canciones en la carpeta musica: se usa $($cancion.Name) (el menú toca una sola)."
    }
    New-Item -ItemType Directory -Force $salida | Out-Null
    $destino = Join-Path $salida 'musica.wav'
    try {
        Add-Type -AssemblyName System.Runtime.WindowsRuntime
        $null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
        $null = [Windows.Media.Transcoding.MediaTranscoder, Windows.Media.Transcoding, ContentType = WindowsRuntime]
        $null = [Windows.Media.MediaProperties.MediaEncodingProfile, Windows.Media.MediaProperties, ContentType = WindowsRuntime]
        $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
        $esperar = {
            param($op, [type]$tipo, [string]$interfaz)
            $m = ($asTask | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq $interfaz }).MakeGenericMethod($tipo)
            $t = $m.Invoke($null, @($op)); $t.Wait(-1) | Out-Null
            if ($interfaz -eq 'IAsyncOperation`1') { $t.Result }
        }
        $entrada = & $esperar ([Windows.Storage.StorageFile]::GetFileFromPathAsync($cancion.FullName)) ([Windows.Storage.StorageFile]) 'IAsyncOperation`1'
        $dir = & $esperar ([Windows.Storage.StorageFolder]::GetFolderFromPathAsync((Resolve-Path -LiteralPath $salida).Path)) ([Windows.Storage.StorageFolder]) 'IAsyncOperation`1'
        $archivo = & $esperar ($dir.CreateFileAsync('musica.wav', [Windows.Storage.CreationCollisionOption]::ReplaceExisting)) ([Windows.Storage.StorageFile]) 'IAsyncOperation`1'
        $perfil = [Windows.Media.MediaProperties.MediaEncodingProfile]::CreateWav([Windows.Media.MediaProperties.AudioEncodingQuality]::High)
        $perfil.Audio.SampleRate = 22050; $perfil.Audio.ChannelCount = 2; $perfil.Audio.BitsPerSample = 16
        $perfil.Audio.Bitrate = 22050 * 2 * 16
        $conversor = New-Object Windows.Media.Transcoding.MediaTranscoder
        $prep = & $esperar ($conversor.PrepareFileTranscodeAsync($entrada, $archivo, $perfil)) ([Windows.Media.Transcoding.PrepareTranscodeResult]) 'IAsyncOperation`1'
        if (-not $prep.CanTranscode) { throw "Windows no la puede leer ($($prep.FailureReason))" }
        & $esperar ($prep.TranscodeAsync()) ([double]) 'IAsyncActionWithProgress`1'
    } catch {
        if (Test-Path -LiteralPath $destino) { Remove-Item -LiteralPath $destino -Force }
        $avisos += "No se pudo convertir la canción musica\$($cancion.Name): el menú queda sin música. Probá pasarla a WAV."
    }
    return $avisos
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
    $prestamo = $null
    try {
        Set-Location $Raiz

        Write-Paso 'Preparando la lista de juegos y las portadas'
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
            if ($SinRespaldo) { $argumentos += ' -SinRespaldo' }
            Start-Process powershell.exe -Verb RunAs -ArgumentList $argumentos
            return 0
        }

        if ($sinJuegos -and $Modo -eq 'Actualizar') {
            Write-Host "`nLa biblioteca no tiene juegos: si seguís, se BORRAN todos los juegos de la SD." -ForegroundColor Yellow
            if ((Read-Host 'Escribí SI para continuar') -cne 'SI') { throw 'Cancelado: no se tocó la SD.' }
        }

        if ($Modo -in @('Fabrica', 'Reinstalar') -and -not (Test-Path $FabricaWin)) {
            throw "Falta la imagen de fábrica $FabricaWin."
        }
        if ($Modo -eq 'Fabrica') {
            Write-Host "`nATENCIÓN: se va a BORRAR TODO el disco $($disco.Number) ($($disco.FriendlyName), $gb GB) para grabar el sistema de fábrica" -ForegroundColor Red
            Write-Host "Contenido según Windows: $(Get-DescripcionVolumenes $disco)"
            if ((Read-Host 'Escribí SI para continuar') -cne 'SI') { throw 'Cancelado: no se tocó la SD.' }
        }

        if ($Modo -eq 'Probar') {
            Write-Host "`nATENCIÓN: la prueba BORRA TODO el disco $($disco.Number) ($($disco.FriendlyName), $gb GB)" -ForegroundColor Red
            Write-Host "Contenido según Windows: $(Get-DescripcionVolumenes $disco)"
            if ((Read-Host 'Escribí SI para continuar') -cne 'SI') { throw 'Cancelado: no se tocó la SD.' }
        }

        if ($Modo -eq 'Reparar') {
            Write-Host "`nSe va a revisar y, si hace falta, reparar el sistema de archivos de la SD (disco $($disco.Number), $gb GB)." -ForegroundColor Yellow
            Write-Host 'Antes se guardan en la PC las partidas, las tablas de la SD y lo que se pueda rescatar de las partidas dañadas. Los juegos no se tocan.'
            if ((Read-Host 'Escribí SI para continuar') -cne 'SI') { throw 'Cancelado: no se tocó la SD.' }
        }

        if ($Modo -eq 'Reinstalar') {
            Write-Host "`nATENCIÓN: se va a BORRAR TODO el disco $($disco.Number) ($($disco.FriendlyName), $gb GB)" -ForegroundColor Red
            Write-Host "Contenido según Windows: $(Get-DescripcionVolumenes $disco)"
            Write-Host 'Antes de borrar se respaldan en la PC las partidas que tenga la SD, y al final vuelven a la SD. Tu biblioteca no se toca.'
            if ((Read-Host 'Escribí SI para continuar') -cne 'SI') { throw 'Cancelado: no se tocó la SD.' }
        }

        $config = Get-Content $Ajustes -Raw -Encoding UTF8 | ConvertFrom-Json
        $biblioteca = $config.biblioteca
        $generado = Get-RutaGenerado $biblioteca
        $bibWsl = ConvertTo-RutaWsl $biblioteca
        $genWsl = ConvertTo-RutaWsl $generado
        if ($Modo -in 'Actualizar', 'Reinstalar') {
            foreach ($aviso in @(Convert-ImagenesMenu $biblioteca $generado)) { Write-Host "  Aviso: $aviso" -ForegroundColor Yellow }
            foreach ($aviso in @(Convert-MusicaMenu $biblioteca $generado)) { Write-Host "  Aviso: $aviso" -ForegroundColor Yellow }
        }
        $scripts = ConvertTo-RutaWsl "$Raiz\imagen"

        Write-Paso 'Prestándole la SD a Ubuntu'
        # Windows no deja escribir sobre una unidad montada (y una SD extraíble no se puede poner fuera
        # de línea): el préstamo bloquea y desmonta las unidades de la SD mientras dura.
        $volumenes = @(Get-Partition -DiskNumber $disco.Number -ErrorAction SilentlyContinue |
            Get-Volume -ErrorAction SilentlyContinue | Where-Object { $_.Path } | ForEach-Object { $_.Path.TrimEnd('\') })
        $bloquear = ($volumenes | ForEach-Object { "--bloquear `"$_`"" }) -join ' '
        $argPrestamo = "-u `"$Raiz\pc\prestar_disco.py`" \\.\PhysicalDrive$($disco.Number) --puerto $Puerto --tamano $($disco.Size) --espera 120 $bloquear"
        $python = "$(& py -3 -c 'import sys; print(sys.executable)')".Trim()   # directo: cortar a py.exe no corta a Python
        $prestamo = Start-Process $python -ArgumentList $argPrestamo -PassThru -NoNewWindow
        $null = $prestamo.Handle   # sin esto PowerShell 5.1 pierde el código de salida

        switch ($Modo) {
            'Reinstalar' { Write-Paso 'Respaldando partidas, grabando el sistema de fábrica y copiando la biblioteca (alrededor de una hora)' }
            'Revisar' { Write-Paso 'Leyendo la SD desde Ubuntu' }
            'Reparar' { Write-Paso 'Revisando y reparando la SD' }
            'Probar' { Write-Paso 'Midiendo la capacidad real de la SD' }
            'Fabrica' { Write-Paso 'Grabando el sistema de fábrica (alrededor de una hora: grabar y verificar)' }
            default { Write-Paso 'Copiando tus juegos a la SD' }
        }
        $fabricaWsl = if ($Modo -in @('Fabrica', 'Reinstalar')) { ConvertTo-RutaWsl $FabricaWin } else { '' }
        Invoke-Wsl bash "$scripts/con_sd.sh" $Puerto @(Get-AccionUbuntu $Modo $bibWsl $genWsl $fabricaWsl)

        if (-not $prestamo.WaitForExit(30000)) { throw 'Ubuntu terminó, pero la SD no se liberó. Reiniciá la PC antes de sacarla.' }
        if ($prestamo.ExitCode -ne 0) { throw "El préstamo de la SD terminó con error ($($prestamo.ExitCode))." }
        $prestamo = $null
        if ($Modo -eq 'Fabrica') {
            Write-Host "`nListo: la SD tiene el sistema de fábrica. Ponela en el stick (si Windows ofrece formatearla, tocá Cancelar)." -ForegroundColor Green
            return 0
        }
        if ($Modo -eq 'Probar') {
            Write-Host "`nListo: la SD tiene la capacidad que dice. Ya se puede usar Reinstalar." -ForegroundColor Green
            return 0
        }
        if ($Modo -eq 'Revisar') {
            Write-Host "`nListo: la SD se leyó bien desde Ubuntu. No se escribió nada." -ForegroundColor Green
            return 0
        }
        if ($Modo -eq 'Reparar') {
            Write-Host "`nListo: la SD quedó sana. Ahora podés correr ""Actualizar GameStick.bat"" (si Windows ofrece formatearla, tocá Cancelar)." -ForegroundColor Green
            return 0
        }
        Write-Host "`nListo. Ya podés sacar la SD y ponerla en el stick (si Windows ofrece formatearla, tocá Cancelar)." -ForegroundColor Green
        return 0
    }
    catch {
        Write-Host "`nERROR: $($_.Exception.Message)" -ForegroundColor Red
        return 1
    }
    finally {
        if ($prestamo -and -not $prestamo.HasExited) { Stop-Process -Id $prestamo.Id -Force -ErrorAction SilentlyContinue }
        if ($Elevado) { Read-Host "`nPresioná Enter para cerrar" | Out-Null }
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    exit (Invoke-GameStick)
}
