#!/bin/sh
cd "$(dirname "$0")" || exit 1
S=""; [ "$(id -u)" != 0 ] && S=sudo
ok() { "$1" -c 'import sys,venv,ensurepip; sys.exit(sys.version_info<(3,9))' 2>/dev/null; }
find_py() { for p in python3.12 python3.11 python3; do ok $p && { PY=$p; return 0; }; done; return 1; }
if ! find_py; then
  if command -v apt-get >/dev/null; then $S apt-get update && $S apt-get install -y python3 python3-venv
  elif command -v dnf >/dev/null; then $S dnf install -y python3.11 || $S dnf install -y python3
  elif command -v yum >/dev/null; then $S yum install -y python3.11
  elif command -v pacman >/dev/null; then $S pacman -Sy --noconfirm python
  elif command -v zypper >/dev/null; then $S zypper install -y python311
  elif command -v apk >/dev/null; then $S apk add python3 gcc musl-dev python3-dev linux-headers
  elif command -v brew >/dev/null; then brew install python
  fi
  find_py || { echo "Pasang Python 3.9+ dulu."; exit 1; }
fi
if [ ! -f venv/ok3 ]; then
  $PY -m venv venv && venv/bin/pip install aiohttp mss pillow psutil || exit 1
  case "$(uname)" in Darwin) venv/bin/pip install pynput ;; *) venv/bin/pip install python-xlib ;; esac || exit 1
  touch venv/ok3
fi
exec venv/bin/python app/manage.py "$@"
