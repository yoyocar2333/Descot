"""Compare our padded identity stage to the pinned backend's own gallery."""
import hashlib,json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from tqec.gallery.move_rotation import move_rotation
import tqec.gallery.move_rotation as unused
from native_reorientation import reorientation_piece
from tqec.utils.position import Position3D

rows=[]
for ori in (0,1):
    gallery=move_rotation();g,_=reorientation_piece([[0,0]],[ori],(3,3))
    cubes={};edges=[]
    def point(p):
        x,y,z=p.as_tuple();return (y,x,z) if ori==0 else (x,y,z)
    for c in gallery.cubes:
        pos=point(c.position)
        if c.is_port:kind='P'
        else:
            kind=str(c.kind).translate(str.maketrans('XZ','ZX'))
            if ori==0:kind=kind[1]+kind[0]+kind[2]
        cubes[pos]=kind
    for p in gallery.pipes:edges.append((point(p.u.position),point(p.v.position),p.kind.has_hadamard))
    # The old3-block normalization adds exactly one straight output-memory block.
    cubes[(1,1,2)]='ZXZ' if ori else 'XZZ';cubes[(1,1,3)]='P';edges.append(((1,1,2),(1,1,3),False))
    assert cubes=={c.position.as_tuple():'P' if c.is_port else str(c.kind) for c in g.cubes}
    def normalized(edges):return sorted((tuple(sorted([a,b])),h) for a,b,h in edges)
    assert normalized(edges)==normalized([(p.u.position.as_tuple(),p.v.position.as_tuple(),p.kind.has_hadamard) for p in g.pipes])
    rows.append(dict(orientation=ori,backend_operation='tqec.gallery.move_rotation',color_dual=True,swap_spatial_xy=ori==0,
        gallery_blocks_z=2,extra_output_memory_blocks_z=1,padded_blocks_z=3,cube_and_pipe_equality=True))
path=ROOT/'.venv/lib/python3.12/site-packages/tqec/gallery/move_rotation.py'
print(json.dumps(dict(backend_commit='50fa2210597632a79bd266b56a5fb8d9b00747bb',source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),cases=rows,new_physical_compiles=0,new_shots=0),indent=2))
