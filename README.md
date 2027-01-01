# RemoteKu

Self-hosted remote desktop dan web terminal berbasis Python, diakses dari browser lewat LAN atau Tailscale.

![License](https://img.shields.io/badge/license-MIT-green) ![Python](https://img.shields.io/badge/python-3.9%2B-blue) ![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey) ![Status](https://img.shields.io/badge/status-experimental-orange)

> [!WARNING]
> **TAHAP PENGEMBANGAN AWAL**
>
> Pengujian sejauh ini baru dilakukan di lingkungan Windows 10 dan Red Hat. Kompatibilitas di lingkungan lain belum sepenuhnya terverifikasi. Uji sendiri sebelum dipakai di produksi; risiko penggunaan pada sistem yang belum teruji ditanggung pengguna.

## Arsitektur

```text
Browser  --HTTP + WebSocket-->  server.py (aiohttp)
                                  |-- Capture   : mss + Pillow (JPEG)
                                  |-- Input     : WinAPI / XTest / pynput
                                  |-- Terminal  : PTY shell (Linux, macOS)
                                  `-- Transfer  : clipboard dan file
```

| Endpoint | Fungsi | Autentikasi |
|---|---|---|
| `GET /` | Dashboard | halaman publik di jaringan privat |
| `GET /desktop` | Remote desktop | halaman publik di jaringan privat |
| `GET /status` | Status mesin | tanpa password |
| `WS /dash` | Statistik dan terminal | password |
| `WS /ws` | Layar dan input | password |
| `/clip`, `/upload`, `/file` | Clipboard dan file | token sesi |

Server hanya menerima IP privat dan rentang Tailscale. Lima kali salah password memblokir IP selama 15 menit.

## Quick start

```bash
git clone https://github.com/alexyugo14/RemoteKu.git
cd RemoteKu
```

| OS | Perintah | Catatan |
|---|---|---|
| Windows | `INSTALL.bat` | password minimal 12 karakter |
| Linux / server headless | `sh run.sh` | headless: dashboard dan terminal saja |
| macOS | `sh run.sh` | izinkan Screen Recording dan Accessibility |

Lalu buka `http://<ip>:8765`.

### Tailscale di RHEL

| Pilihan | Cara kerja |
|---|---|
| Dengan subscription | daftar akun Red Hat, lalu pasang lewat `dnf` |
| Tanpa subscription | binary statis resmi Tailscale, checksum diperiksa; update dengan `sudo tailscale update` |

**Login Tailscale:** menu **7** menampilkan link dan QR code, jadi bisa login lewat HP.

### Dukungan per sistem

| Sistem yang di-remote | Desktop | Terminal web | Dashboard |
|---|:-:|:-:|:-:|
| Windows | ya | tidak | ya |
| macOS | ya (butuh izin) | ya | ya |
| Linux X11 | ya | ya | ya |
| Linux GNOME Wayland | ya (monitor utama) | ya | ya |
| Linux Wayland lain (KDE, Sway) | belum | ya | ya |
| Linux tanpa desktop | tidak | ya | ya |

Android, iOS, dan BSD belum didukung sebagai komputer yang di-remote. Untuk mengakses, cukup browser di perangkat apa pun. Cek komputer Anda lewat menu **c**.

## Konfigurasi

File di `data/` dibuat otomatis dan tidak ikut di-commit.

| File | Isi |
|---|---|
| `config.json` | `port`, `bind` (`all` atau `tailscale`), `terminal` |
| `kode.txt` | password (plain text) |
| `port.txt` | port aktif; fallback acak 8766-8799 jika port terpakai |
| `log.txt` | log mode latar belakang |

## Fitur

- Remote desktop: mouse, keyboard, sentuh, multi-monitor
- Preset kualitas, target 15/30/60 FPS, indikator FPS dan latensi
- Clipboard teks dan transfer file dua arah (tempel file otomatis hanya di Windows)
- Dashboard CPU, RAM, disk dengan grafik, uptime, dan web terminal
- Service: Scheduled Task (Windows), systemd user (Linux), launchd (macOS)

**Di HP:** ketuk untuk klik, tahan untuk klik kanan, dua jari untuk scroll.

<details>
<summary><b>Menu terminal</b> (<code>run.sh</code> / <code>run.bat</code>)</summary>

| No | Fungsi |
|:-:|---|
| 1 | Ganti password |
| 2 | Pengaturan |
| 3 | Jalankan di latar belakang |
| 4 | Stop latar belakang |
| 5 | Jalankan di jendela ini |
| 6 | Uninstall |
| 7 | Pasang / login Tailscale |
| 8 | Buka port firewall |
| 9 | Siapkan clipboard (`xclip`, dengan atau tanpa subscription di RHEL) |
| 0 | Keluar |

</details>

<details>
<summary><b>Struktur folder</b></summary>

```text
RemoteKu/
├── INSTALL.bat        pasang di Windows
├── STOP.bat           matikan server (minta password)
├── PULIHKAN.bat       cabut dan pulihkan Windows (minta password)
├── run.bat / run.sh   menu terminal
├── uninstall.sh       cabut di Linux/macOS
├── push.bat           upload ke GitHub (untuk pemilik repo)
├── app/               program server
├── web/               tampilan browser
├── windows/           skrip pendukung Windows
├── data/              dibuat otomatis: password, port, log
└── Transfer/          dibuat otomatis: file kiriman
```

</details>

## Checklist unattended

- [ ] Jangan lock atau shutdown, cukup matikan monitor
- [ ] Nonaktifkan *key expiry* di Tailscale
- [ ] Tes dari HP memakai data seluler
- [ ] Siapkan Chrome Remote Desktop sebagai cadangan
- [ ] Ingat: di Windows, setelah restart harus login dulu

## Troubleshooting

| Gejala | Solusi |
|---|---|
| Tidak bisa diakses dari perangkat lain | Cek firewall (menu 8), opsi "hanya Tailscale" (menu 2), dan jaringan |
| Layar hitam di GNOME Wayland (mis. RHEL 10) | Butuh `python3-gobject pipewire-gstreamer gstreamer1-plugins-base`; jalankan ulang menu 3 dari dalam sesi desktop. Log: `journalctl --user -u remoteku` |
| Popup UAC tidak bisa diklik | Jalankan ulang `INSTALL.bat` |
| Error lain | Lihat `data/log.txt` |

## Keamanan

> [!CAUTION]
> RemoteKu memberi **akses penuh** ke komputer. Di mode Windows lengkap, server berjalan sebagai SYSTEM.

- Pakai password yang kuat dan unik.
- Akses lewat Tailscale karena terenkripsi. HTTP di Wi-Fi biasa **tidak** terenkripsi.
- Jangan pernah port-forward ke internet.
- Hanya pasang di komputer milik Anda atau yang Anda diizinkan kelola.

## Uninstall

Linux/macOS: `sh uninstall.sh` • Windows: `PULIHKAN.bat`

## Lisensi

[MIT](LICENSE) © 2027 Arif Rachman

Pustaka pihak ketiga (aiohttp, mss, Pillow, psutil, python-xlib, pynput, xterm.js) memakai lisensinya masing-masing. PsExec milik Microsoft Sysinternals, diunduh saat instalasi, tidak termasuk lisensi MIT ini, dan jangan ikut disebarkan.
