#!/usr/bin/env python3
# Timestamp: 2026-11-07
# Version: 1.0.0
# Author & Credits: https://www.alawise.es/1-s
"""Review or install the Excalibur Mic 1 collector without starting it."""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tempfile


PTH_SRC = Path(__file__).resolve().parent
PTH_RAD = Path("/var/www/kamala.pro/html")
PTH_CFG = Path("/etc/kamala/crystallization.json")
PTH_SYS = Path("/var/lib/kamala-crystallization")
TXT_USR = "kamala-crystallization"
TXT_TEL = "telemetry-crystallization"
TXT_EXM = "crystallization.example.json"
TXT_APL = "crystallization_feed.py"
TXT_SER = TXT_USR + ".service"
TXT_TMR = TXT_USR + ".timer"


def val_pth(pth_fil):
    pth_fil = pth_fil.absolute()
    if not re.fullmatch(r"/[A-Za-z0-9_./-]+", str(pth_fil)) or pth_fil.resolve() != pth_fil:
        raise ValueError(f"Use a normalized path without symbolic links: {pth_fil}")
    return pth_fil


def val_dir(pth_dir, dat_uid):
    val_pth(pth_dir)
    if pth_dir.exists():
        sys_st = pth_dir.stat()
        if not stat.S_ISDIR(sys_st.st_mode) or sys_st.st_mode & 0o022 or sys_st.st_uid not in dat_uid:
            raise ValueError(f"Unsafe directory ownership or permissions: {pth_dir}")


def valida(pth_rad, cnt_uid):
    pth_rad = val_pth(pth_rad)
    if not pth_rad.is_dir() or not (pth_rad / "index.html").is_file():
        raise ValueError("--root must be the existing site HTML directory.")
    for txt_nom in (TXT_APL, TXT_SER, TXT_TMR, TXT_EXM):
        if not (PTH_SRC / txt_nom).is_file() or (PTH_SRC / txt_nom).is_symlink():
            raise ValueError(f"Collector package is incomplete: {txt_nom}")
    pth_tel = pth_rad / TXT_TEL
    val_dir(pth_tel, (0, cnt_uid))
    if pth_tel.exists():
        for pth_fil in pth_tel.iterdir():
            if pth_fil.is_symlink() or not pth_fil.is_file() or not (
                    pth_fil.name == "state.json" or pth_fil.name.startswith(".crystallization-")):
                raise ValueError(f"The telemetry directory contains an unrelated entry: {pth_fil.name}")
    return pth_rad


def cpy_fil(pth_fil, txt_val, cnt_mod, cnt_gid=0):
    pth_tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=pth_fil.parent,
                                         prefix=".kamala-", delete=False) as sys_fil:
            pth_tmp = Path(sys_fil.name)
            os.fchown(sys_fil.fileno(), 0, cnt_gid)
            os.fchmod(sys_fil.fileno(), cnt_mod)
            sys_fil.write(txt_val)
        os.replace(pth_tmp, pth_fil)
    finally:
        if pth_tmp is not None:
            pth_tmp.unlink(missing_ok=True)


def instala(pth_rad, dat_usr):
    if os.geteuid() != 0:
        raise PermissionError("Run --install as root.")
    pth_tel = pth_rad / TXT_TEL
    sys_chk = subprocess.run(["/usr/bin/python3", "-I", "-c", "from PIL import Image; from scipy import ndimage"],
                             capture_output=True)
    if sys_chk.returncode != 0:
        raise ValueError("Install python3-pillow, python3-numpy, and python3-scipy first.")
    pth_apl = Path("/usr/local/libexec/kamala") / TXT_APL
    pth_ser = Path("/etc/systemd/system") / TXT_SER
    pth_tmr = pth_ser.with_name(TXT_TMR)
    dat_txt = {
        pth_apl: (PTH_SRC / TXT_APL).read_text(),
        pth_ser: (PTH_SRC / TXT_SER).read_text().replace(str(PTH_RAD / TXT_TEL), str(pth_tel)),
        pth_tmr: (PTH_SRC / TXT_TMR).read_text(),
    }
    for pth_fil in (*dat_txt, PTH_CFG):
        val_dir(pth_fil.parent, (0,))
        val_pth(pth_fil)
        if pth_fil.exists() and (not pth_fil.is_file() or pth_fil.stat().st_uid != 0):
            raise ValueError(f"Installation target is not a root-owned regular file: {pth_fil}")
    if PTH_CFG.exists() and PTH_CFG.stat().st_mode & 0o022:
        raise ValueError(f"Configuration must be writable only by root: {PTH_CFG}")
    val_dir(PTH_SYS, (0, dat_usr.pw_uid if dat_usr else 0))
    pth_bak = Path("/var/backups/kamala-crystallization")
    val_dir(pth_bak, (0,))

    if dat_usr is None:
        subprocess.run(["useradd", "--system", "--user-group", "--no-create-home",
                        "--home-dir", "/", "--shell", "/usr/sbin/nologin", TXT_USR], check=True)
        dat_usr = pwd.getpwnam(TXT_USR)
    for pth_dir, cnt_mod in ((pth_tel, 0o755), (PTH_SYS, 0o700)):
        pth_dir.mkdir(mode=cnt_mod, exist_ok=True)
        os.chown(pth_dir, dat_usr.pw_uid, dat_usr.pw_gid)
        pth_dir.chmod(cnt_mod)
    pth_bak /= datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    pth_bak.mkdir(mode=0o700, parents=True)
    for pth_fil, txt_val in dat_txt.items():
        pth_fil.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        if pth_fil.exists():
            shutil.copy2(pth_fil, pth_bak / pth_fil.name)
        cpy_fil(pth_fil, txt_val, 0o644)
    PTH_CFG.parent.mkdir(mode=0o755, exist_ok=True)
    if not PTH_CFG.exists():
        cpy_fil(PTH_CFG, (PTH_SRC / TXT_EXM).read_text(), 0o640, dat_usr.pw_gid)
    else:
        os.chown(PTH_CFG, 0, dat_usr.pw_gid)
        PTH_CFG.chmod(0o640)
    if shutil.which("restorecon"):
        subprocess.run(["restorecon", "-R", str(pth_tel), str(PTH_SYS),
                        *(str(pth_fil) for pth_fil in dat_txt), str(PTH_CFG)], check=True)
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    print(f"Installed {TXT_SER} and {TXT_TMR}. Existing settings retained.")
    print(f"Backup: {pth_bak}")


def main():
    sys_cfg = argparse.ArgumentParser(description=__doc__)
    sys_cfg.add_argument("--root", type=Path, default=PTH_RAD)
    sys_cfg.add_argument("--install", action="store_true")
    cfg_apl = sys_cfg.parse_args()
    try:
        try:
            dat_usr = pwd.getpwnam(TXT_USR)
        except KeyError:
            dat_usr = None
        if dat_usr and (dat_usr.pw_uid == 0 or dat_usr.pw_gid == 0 or dat_usr.pw_shell not in (
                "/usr/sbin/nologin", "/sbin/nologin", "/bin/false")):
            raise ValueError("The existing account is not a dedicated non-login service account.")
        pth_rad = valida(cfg_apl.root, dat_usr.pw_uid if dat_usr else 0)
        if cfg_apl.install:
            instala(pth_rad, dat_usr)
        else:
            print("Dry run: no files or accounts changed.")
        print(f"Public snapshot: {pth_rad / TXT_TEL / 'state.json'}")
        print(f"Private state: {PTH_SYS}")
        print(f"Start: sudo systemctl enable --now {TXT_TMR}")
    except (OSError, ValueError, subprocess.SubprocessError) as sys_err:
        sys_cfg.exit(1, f"Installation stopped: {sys_err}\n")


if __name__ == "__main__":
    main()
