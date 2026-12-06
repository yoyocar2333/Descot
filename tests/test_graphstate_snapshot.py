import hashlib,json,zipfile
from pathlib import Path
import importlib.util
import pytest

spec=importlib.util.spec_from_file_location('graphstate_snapshot',Path('results/native_graphstate_2026-12-07/restore_snapshot.py'))
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


def fixture(root,unsafe=False):
    a=root/'archives';a.mkdir();z=a/'input.zip'
    prefix='results/fixed/artifacts'
    with zipfile.ZipFile(z,'w') as archive:
        archive.writestr(prefix+'/a.txt',b'fixed source')
        archive.writestr(prefix+('/../../outside' if unsafe else '/b.bin'),bytes(range(256)))
    data=z.read_bytes();parts=[]
    for i,offset in enumerate(range(0,len(data),100)):
        path=a/f'input.zip.part-{i:03}';part=data[offset:offset+100];path.write_bytes(part)
        parts.append(dict(path=str(path.relative_to(root)),bytes=len(part),sha256=hashlib.sha256(part).hexdigest()))
    z.unlink();m=root/'parts.json';m.write_text(json.dumps(dict(archive='input.zip',result_prefix=prefix,bytes=len(data),files=2,sha256=hashlib.sha256(data).hexdigest(),parts=parts)))
    return m,data


def test_lossless_parts_restore_and_idempotent_raw_records(tmp_path):
    m,data=fixture(tmp_path);first=module.restore(tmp_path,m);second=module.restore(tmp_path,m)
    assert first['restored']==2 and second['unchanged']==2 and second['restored']==0
    assert (tmp_path/'archives/input.zip').read_bytes()==data
    assert (tmp_path/'results/fixed/artifacts/b.bin').read_bytes()==bytes(range(256))


@pytest.mark.parametrize('which',['archive','result'])
def test_existing_different_teammate_bytes_are_preserved(tmp_path,which):
    m,_=fixture(tmp_path);p=tmp_path/('archives/input.zip' if which=='archive' else 'results/fixed/artifacts/a.txt')
    p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'teammate')
    with pytest.raises(FileExistsError):module.restore(tmp_path,m)
    assert p.read_bytes()==b'teammate'


def test_corrupted_part_is_rejected_before_assembly(tmp_path):
    m,_=fixture(tmp_path);p=tmp_path/'archives/input.zip.part-000';p.write_bytes(b'wrong')
    with pytest.raises(ValueError,match='part hash'):module.restore(tmp_path,m)
    assert not (tmp_path/'archives/input.zip').exists()


def test_unsafe_member_never_escapes_result_prefix(tmp_path):
    m,_=fixture(tmp_path,unsafe=True)
    with pytest.raises(ValueError,match='Unsafe snapshot member'):module.restore(tmp_path,m)
    assert not (tmp_path/'results/outside').exists()
