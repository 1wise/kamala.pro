#!/usr/bin/env python3
"""Install only the bilingual cultural article and postcards in an existing Kamala webroot."""
import argparse
from pathlib import Path
import os, re, shutil, tempfile

SRC = Path(__file__).resolve().parents[1] / 'src/molybdomancy/gallery'
MARK = '<!-- KAMALA-MOLYBDOMANCY-ANNUAL-2027 -->'
END = '<!-- /KAMALA-MOLYBDOMANCY-ANNUAL-2027 -->'
LINKS = {
    'techniques/molybdomancy/index.html': ('Finnish New Year', 'Shapes and shadows', 'Read the tradition and explore the annual postcards', '/techniques/molybdomancy/gallery/index.html'),
    'es/techniques/molybdomancy/index.html': ('Año Nuevo finlandés', 'Formas y sombras', 'Leer la tradición y descubrir las postales anuales', '/techniques/molybdomancy/gallery/es.html'),
}
def section(values):
    label,title,link,url=values
    return f'{MARK}<section class="section technique-context" id="postales-anuales"><div class="eyebrow">{label}</div><h2>{title}</h2><a class="button" href="{url}">{link} ↗</a></section>{END}'

def main():
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('--check',action='store_true')
    args=p.parse_args()
    root=args.root.resolve(strict=True)
    # Verify both files and all assets before changing any public data.
    pending={}
    for rel,values in LINKS.items():
        dst=root/rel
        if not dst.is_file() or dst.is_symlink(): raise SystemExit(f'No Kamala chapter: {dst}')
        old=dst.read_text()
        if old.count('</main>')!=1 or 'molybdomancy' not in old.lower():
            raise SystemExit(f'Unexpected chapter HTML: {dst}')
        new=re.sub(re.escape(MARK)+r'.*?'+re.escape(END),'',old,flags=re.S)
        if MARK in new or END in new: raise SystemExit(f'Malformed marker: {dst}')
        pending[dst]=new.replace('</main>',section(values)+'</main>',1)
    for name in ('index.html','es.html'):
        html=(SRC/name).read_text()
        for rel in re.findall(r'(?:href|src)="(images/[^"]+|gallery.css)"',html):
            if not (SRC/rel).is_file(): raise SystemExit(f'Missing gallery file: {rel}')
    if args.check:
        print('Kamala article preflight OK: both chapter pages and all assets')
        return
    gallery=root/'techniques/molybdomancy/gallery'
    if gallery.is_symlink(): raise SystemExit('Gallery is a symlink')
    gallery.mkdir(exist_ok=True)
    # Preserve any unrelated gallery files; replace only files supplied by this release.
    for source in SRC.rglob('*'):
        if not source.is_file(): continue
        dst=gallery/source.relative_to(SRC)
        dst.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as tmp:
            temp=Path(tmp.name)
        shutil.copyfile(source,temp); os.chmod(temp,0o644); os.replace(temp,dst)
    for dst,body in pending.items():
        if dst.read_text()==body: continue
        with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False,mode='w',encoding='utf-8') as tmp:
            temp=Path(tmp.name); tmp.write(body)
        os.chmod(temp, dst.stat().st_mode & 0o777)
        os.replace(temp,dst)
    print('Kamala: tradición finlandesa y postales anuales instaladas (ES/EN)')
if __name__=='__main__': main()
