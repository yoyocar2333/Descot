"""Restore the identical frozen ZIP from small connector-compatible parts.

Only publication transport changes. Verify every part and the original ZIP
hash; preserve all existing differing archives/results and reject unsafe paths.
"""
import argparse,hashlib,json,os,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
MANIFEST=Path(__file__).with_name('archive_parts.json')


def digest(path):
    with path.open('rb') as source:return hashlib.file_digest(source,'sha256').hexdigest()


def restore(root=ROOT,manifest=MANIFEST):
    root=Path(root).resolve();m=json.loads(Path(manifest).read_text());name=m['archive'];prefix=Path(m['result_prefix'])
    if Path(name).name!=name or prefix.is_absolute() or '..' in prefix.parts or prefix.parts[0]!='results':raise ValueError('Unsafe archive/prefix')
    parts=[]
    for row in m['parts']:
        rel=Path(row['path'])
        if rel.is_absolute() or '..' in rel.parts or len(rel.parts)!=2 or rel.parts[0]!='archives' or not rel.name.startswith(name+'.part-'):raise ValueError('Unsafe snapshot part')
        part=root/rel
        if part.stat().st_size!=row['bytes'] or digest(part)!=row['sha256']:raise ValueError('Snapshot part hash mismatch')
        parts.append(part)
    archive=root/'archives'/name
    if archive.exists():
        if digest(archive)!=m['sha256']:raise FileExistsError('Existing different archive preserved')
    else:
        archive.parent.mkdir(parents=True,exist_ok=True)
        fd,temp=tempfile.mkstemp(prefix=name+'.assemble-',dir=archive.parent);temp=Path(temp)
        try:
            with os.fdopen(fd,'wb') as out:
                for part in parts:
                    with part.open('rb') as inp:
                        while chunk:=inp.read(1024*1024):out.write(chunk)
                out.flush();os.fsync(out.fileno())
            if temp.stat().st_size!=m['bytes'] or digest(temp)!=m['sha256']:raise ValueError('Assembled ZIP hash mismatch')
            os.link(temp,archive)  # exclusive destination: never overwrite a concurrent file
        finally:temp.unlink(missing_ok=True)
    restored=unchanged=0
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist()
        if len(infos)!=m['files']:raise ValueError('Snapshot member count mismatch')
        for info in infos:
            rel=Path(info.filename)
            if rel.is_absolute() or '..' in rel.parts or rel.parts[:len(prefix.parts)]!=prefix.parts or info.is_dir():raise ValueError('Unsafe snapshot member')
            dst=root/rel
            if not dst.resolve().is_relative_to(root):raise ValueError('Unsafe existing result symlink')
            data=z.read(info)
            if dst.exists():
                if dst.read_bytes()!=data:raise FileExistsError('Existing different result preserved: '+str(rel))
                unchanged+=1
            else:dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(data);restored+=1
    return dict(logical_snapshots_verified=1,parts_verified=len(parts),files=m['files'],restored=restored,unchanged=unchanged,
        archive_sha256=m['sha256'],research_new_shots=0)


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('--root',type=Path,default=ROOT);parser.add_argument('--manifest',type=Path,default=MANIFEST)
    args=parser.parse_args();print(json.dumps(restore(args.root,args.manifest)))
