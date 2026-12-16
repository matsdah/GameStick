# GStickOS 1.0.1 por dentro

Obtenido con `imagen/inspeccionar.sh` sobre `GStickOS-1.0.1.img` (1.258.291.200 bytes, sha256 `d438b38b…e73d`).

## Arranque y particiones

- El sector 0 es el cargador de arranque de HiSilicon (`1908 00ea …`, saltos ARM). La zona de la tabla MBR (`0x1BE`–`0x1FF`) la ocupa una tabla de registros de memoria (`0xF8A2xxxx`), sin firma `0x55AA`. **No se puede agregar una tabla de particiones** sin romper el arranque, y Windows ve la tarjeta como disco sin formato.
- Las particiones las define el cargador en `bootargs`:

```
bootargs=mem=256M console=ttyAMA0,115200 root=/dev/mmcblk0p4 rootfstype=ext4 rootwait
  blkdevparts=mmcblk0:1M(boot),1M(bootar),8M(kernel),128M(rootfs),-(free) console=ttyS0 rw
```

| Partición | Desde (bytes) | Tamaño | Contenido |
|---|---|---|---|
| p1 boot | 0 | 1 MiB | cargador |
| p2 bootar | 1048576 | 1 MiB | variables de arranque |
| p3 kernel | 2097152 | 8 MiB | uImage Linux 4.4.35_s40 |
| p4 rootfs | 10485760 | 128 MiB | ext4, BusyBox (26 MB libres) |
| p5 free | 144703488 | hasta el final | ext3 (1 GiB en la imagen), montada en `/mnt/extended` |

- Kernel: tiene `vfat`, no tiene modo USB gadget (el stick no puede presentarse como pendrive) ni exFAT.

## Inicio

- `/etc/init.d/rcS` → `mount -a`, `dropbear` (SSH), scripts `S*`.
- `S90modules` carga los módulos de HiSilicon (`/kmod/load`: video, HDMI, Mali, USB host).
- `S99init` monta `/dev/mmcblk0p5` en `/mnt/extended`, enlaza los módulos del kernel desde ahí, levanta wifi (RTL8188EU) y lanza `/usr/bin/retroarch_starter.sh`.
- `retroarch_starter.sh` relanza RetroArch cada 5 s si no está corriendo:

```
HOME=/root USER=root /mnt/extended/retroarch_angle -c /root/.config/retroarch/retroarch.cfg
```

- `/root/.config/retroarch/retroarch.cfg` no viene en la imagen: RetroArch lo crea en el primer arranque (en la rootfs).

## Partición de datos (p5)

- `retroarch_angle` (ejecutable, 12 MB), `retroarch/` (413 MB: núcleos, assets), `4.4.35_s40/` (módulos del kernel, 51 MB).
- Núcleos en `/mnt/extended/retroarch/cores/` (50): 2048, 81, bluemsx, bsnes (varios), dinothawr, dosbox, fceumm, fmsx, freeintv, fuse, gambatte, genesis_plus_gx, gw, handy, lutro, mame2003, mame2003_plus, mame2015, mednafen (gba, ngp, pce_fast, psx, snes, supergrafx, vb, wswan), mgba, nestopia, numero, nxengine, o2em, prboom, prosystem, quasi88, quicknes, retro8, snes9x, snes9x2005, snes9x2010, tgbdual, tyrquake, vba_next, vbam, virtualjaguar.
- **Sin núcleos de Nintendo 64, PSP, Dreamcast, Saturn ni Atari 2600.**
- `pc/consolas.json` asigna un núcleo por consola; para SNES se eligió `snes9x2010` por rendimiento en este procesador.

## Prueba de hardware

Lector: Genesys Logic USB3.0 Card Reader (05e3:0749) en el hub UGreen; la SD reporta 52.428.800.000 bytes.

- `wsl --mount \\.\PHYSICALDRIVE1 --bare` no sirve: se cuelga y termina en
  `Wsl/Service/AttachDisk/MountDisk/HCS/0x8007000f` (Hyper-V no pasa medios extraíbles).
- usbipd-win 5.3.0 (`usbipd bind --busid 3-3`, `attach --wsl`): el lector llega a Ubuntu, pero las dos
  ranuras responden `Sense Key 0xb, ASC 0x30` y quedan en 0 bytes; no cambia con `sg_start`,
  reinsertar la tarjeta ni el quirk `u,m` de usb-storage. El lector queda "Shared" (inofensivo).
- Lo que sí anda: Windows abre `\\.\PhysicalDriveN` (disco fuera de línea) y lo presta por NBD
  (`pc/prestar_disco.py`, conexión saliente a 127.0.0.1:10811, que WSL reenvía); en Ubuntu
  `socat` une ese puerto con un socket local y `nbd-client -unix` crea `/dev/nbd0`
  (`imagen/con_sd.sh`).
- Prueba de capacidad (Windows, archivos de 1 GiB): 12,9 GB escritos sin errores antes de cortarla.
