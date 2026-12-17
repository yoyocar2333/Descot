"""Read-only candidate geometry on row-major native tile IDs. No duration authority."""
from dataclasses import dataclass, replace
from itertools import permutations


@dataclass(frozen=True)
class Shape:
    data: tuple                 # (control, target)
    bell: tuple                 # local NW, NE, SW, SE
    extensions: tuple          # two separate straight arms
    perimeter: tuple           # eight half-edges, six alternating segments
    turn_first: tuple          # data tiles with incompatible port axes
    transform: tuple           # unit vectors for local east and south

    @property
    def footprint(self):
        a,b = self.extensions
        return frozenset((*self.data,*self.bell,*a,*b))

    def reserve(self, start, end, leases):
        """Return a new geometric lease set or None. Caller owns the time domain."""
        if not 0<=start<end or self.turn_first:
            return None
        if any(start<stop and begin<end and self.footprint.intersection(tiles)
               for begin,stop,tiles in leases):
            return None
        return (*leases,(start,end,self.footprint))


def shapes(w,h,c,t,zc,zt,blocked):
    """All translations, axis permutations and reflections of Fig. 13b, geometry only.

    Coordinate convention: original control north of NE, target west of SW.
    Native orientation 0 means vertical logical Z. A physical X-check edge
    for joint ZZ is the control's logical Z port, not a logical X port.
    """
    if (min(w,h)<1 or c==t or not 0<=c<w*h or not 0<=t<w*h or
            zc not in (0,1) or zt not in (0,1)):
        raise ValueError('invalid endpoints')
    delta = (t%w-c%w,t//w-c//w)
    for i,j in permutations((0,1)):
        a,b = abs(delta[i]),abs(delta[j])
        if min(a,b)<2:
            continue
        u = tuple((-1 if d>0 else 1) if k==i else 0 for k,d in enumerate(delta))
        v = tuple((1 if d>0 else -1) if k==j else 0 for k,d in enumerate(delta))
        # Every vertex lies in the bounding rectangle of c,t. No row wrapping.
        def tile(x,y):
            return c + x*(u[0]+w*u[1]) + y*(v[0]+w*v[1])
        nw,ne,sw,se = bell = tuple(tile(x,y) for y in (b-1,b) for x in (-1,0))
        arms = (tuple(tile(0,y) for y in range(1,b-1)),
                tuple(tile(-x,b) for x in range(2,a)))
        # Stabilizer edge types in cyclic order BEFORE removing the contacts.
        neg = lambda vec: tuple(-d for d in vec)
        edges = ((nw,neg(v),'Z'),(ne,neg(v),'X'),(ne,u,'Z'),(se,u,'Z'),
                 (se,v,'X'),(sw,v,'X'),(sw,neg(u),'Z'),(nw,neg(u),'X'))
        wrong = tuple(q for q,z in ((c,zc),(t,zt)) if z!=i)
        candidate = Shape((c,t),bell,arms,edges,wrong,(u,v))
        if not candidate.footprint.intersection(blocked):
            yield candidate


def preview(shape, w, h, blocks, leases, *, start, switch, end, helpers, mode):
    """Conditional two-action lease, never a score or a protocol certificate.

    Caller supplies the actual rotation side(s) and both intervals in a common
    time domain. Only the first action can change an orientation. The other
    operand may be busy until switch. No route may borrow its data tile.
    """
    if len(shape.turn_first)!=1 or not start<switch<end or mode not in ('sequential','balanced'):
        return None
    q, = shape.turn_first
    if len(helpers)!=(1 if mode=='sequential' else 2) or shape.footprint.intersection(blocks):
        return None
    vectors = [(t%w-q%w,t//w-q//w) for t in helpers]
    if any(not 0<=t<w*h for t in helpers) or any(abs(x)+abs(y)!=1 for x,y in vectors):
        return None
    if mode=='balanced' and any(map(sum,zip(*vectors))):
        return None
    if set(helpers).intersection(set(blocks)|set(shape.data)):
        return None
    first = frozenset((q,*helpers))
    if any(start<b and a<switch and first.intersection(tiles) for a,b,tiles in leases):
        return None
    # Same geometry, one orientation mismatch just resolved.
    return replace(shape,turn_first=()).reserve(switch,end,(*leases,(start,switch,first)))
