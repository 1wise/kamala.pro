#!/usr/bin/env python3
"""Correct the Mic 1 material label without changing its immutable material ID."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import os, shutil, stat, subprocess, tempfile

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--root',type=Path,default=Path('/var/www/kamala.pro/html'))
p.add_argument('--backup-dir',type=Path,default=Path('/var/backups/kamala-crystallization'))
p.add_argument('--apply',action='store_true')
args=p.parse_args()
en_old='Inositol and copper sulfate'
en_new='Copper(II) sulfate pentahydrate (CuSO₄·5H₂O) with inositol'
es_old='Sulfato de inositol y cobre'
es_new='Pentahidrato de sulfato de cobre(II) (CuSO₄·5H₂O) con inositol'
changes=[]
for prefix,old,new in (('',en_old,en_new),('es/',es_old,es_new),('calo/',es_old,es_new)):
    path=args.root/(prefix+'techniques/crystallization/index.html')
    if path.is_symlink() or not path.is_file():
        raise SystemExit(f'No se reconoce la ruta: {path}')
    original=path.read_text(encoding='utf-8')
    if original.count(old)==0 and original.count(new)==2:
        print(f'Ya corregida: {path}'); continue
    if original.count(old)!=2 or original.count(new)!=0 or original.count('value="inositol-cuso4"')!=1:
        raise SystemExit(f'Contenido inesperado, no se modifica nada: {path}')
    changes.append((path,original.replace(old,new)))
    print(f'2 denominaciones: {path}')
if not args.apply or not changes:
    if not args.apply: print('Comprobación completada. Añade --apply para instalar.')
    raise SystemExit(0)
stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
backup=args.backup_dir/('recetario-'+stamp)
backup.mkdir(parents=True,mode=0o700)
for path,_ in changes:
    dest=backup/path.relative_to(args.root)
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(path,dest)
print('Copia:',backup)
def write(path,content):
    st=path.stat()
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.kamala-receta-')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            f.write(content);f.flush();os.fsync(f.fileno())
            os.fchmod(f.fileno(),stat.S_IMODE(st.st_mode))
            if os.geteuid()==0:os.fchown(f.fileno(),st.st_uid,st.st_gid)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
try:
    for path,content in changes:write(path,content)
    if shutil.which('restorecon') and os.geteuid()==0:subprocess.run(['restorecon','-F',*[str(x[0]) for x in changes]],check=True)
except BaseException:
    for path,_ in changes:write(path,(backup/path.relative_to(args.root)).read_text(encoding='utf-8'))
    if shutil.which('restorecon') and os.geteuid()==0:subprocess.run(['restorecon','-F',*[str(x[0]) for x in changes]],check=True)
    raise
print('Recetario actualizado; ID inositol-cuso4 intacto. No se reinicia ningún servicio.')
