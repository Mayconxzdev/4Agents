from pathlib import Path
import hashlib, tempfile, zipfile, stat, sys
ROOT=Path(__file__).resolve().parent
NAME='Portal_SGI_Profissional_v0.5'
DIGEST='0df88a12730fff6650115e74fc19c2507c1826f5ba4d56bf89958d060b8ab5a8'
target=ROOT/NAME
if target.exists():
    if (target/'sgi'/'app.py').is_file() and (target/'.imported.sha256').is_file() and (target/'.imported.sha256').read_text().strip()==DIGEST:
        print('Portal ja importado.');sys.exit(0)
    sys.exit('Pasta existente sem comprovante de importacao: nao sera sobrescrita.')
candidates=[p for d in (ROOT,Path.home()/'Downloads') for p in d.glob(NAME+'_experiencia_guiada*.zip') if p.is_file()]
archive=next((p for p in candidates if hashlib.sha256(p.read_bytes()).hexdigest()==DIGEST),None)
if archive is None:
    sys.exit('Baixe o ZIP v0.5 desta conversa em Downloads ou Gui. Se ja baixou, confira a integridade.')
with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
    dest=Path(tmp)
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            p=Path(item.filename)
            if p.is_absolute() or '..' in p.parts or not p.parts or p.parts[0]!=NAME or stat.S_ISLNK(item.external_attr>>16):
                sys.exit('Arquivo ZIP invalido.')
        if z.testzip() is not None:sys.exit('ZIP corrompido.')
        z.extractall(dest)
    extracted=dest/NAME
    if not (extracted/'sgi'/'app.py').is_file():sys.exit('Codigo ausente.')
    (extracted/'.imported.sha256').write_text(DIGEST,encoding='ascii')
    extracted.rename(target)
print('Portal importado e integridade SHA-256 verificada.')
