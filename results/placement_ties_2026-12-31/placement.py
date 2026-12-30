"""A post-anneal tie-break. No historical schedules, times or labels enter this module."""
from itertools import combinations
import random
from time import perf_counter

import networkx as nx
import numpy as np
from qiskit import qasm2

from ta_cost.model import TileClock, TileMapping


def dependencies(circuit):
    """Transitive predecessor masks through every wire, including classical outputs."""
    last, ancestors, parity, cx = {}, [], [0]*circuit.num_qubits, {}
    for i, inst in enumerate(circuit.data):
        gate = inst.operation.name
        if gate not in {"h","sdg","id","measure","cx"} or inst.operation.params:
            raise ValueError("Outside the static placement experiment")
        wires = inst.qubits + inst.clbits
        mask = 0
        for wire in wires:
            mask |= last.get(wire, 0)
        ancestors.append(mask)
        for wire in wires:
            last[wire] = mask | (1 << i)
        qs = [circuit.find_bit(q).index for q in inst.qubits]
        if gate == "h":
            parity[qs[0]] ^= 1
        if gate == "cx":
            cx[i] = {q:parity[q] for q in qs}
    return [(i,j) for i,j in combinations(cx,2) if not ancestors[j] & (1 << i)], cx


def neighbors(sites):
    yield sites
    for a,b in combinations(range(len(sites)), 2):
        new = list(sites)
        new[a],new[b] = new[b],new[a]
        yield tuple(new)


def flatten(mapping, width):
    return tuple(int(mapping[q][1]*width + mapping[q][0]) for q in range(len(mapping)))


def coordinates(sites, width):
    return {i:(t%width,t//width) for i,t in enumerate(sites)}


def probe(program, arch, sites, router, pairs, cx, flip):
    """Try both native orderings. An edge is only a witness of local compatibility."""
    clock = TileClock(program, arch, list(enumerate(sites)), router)
    graph, traces = nx.Graph(), []
    for i,j in pairs:
        gates = {k:list(cx[k]) for k in (i,j)}
        if not set(gates[i]).isdisjoint(gates[j]):
            raise ValueError("Shared wire")
        orientation = dict(clock.orientation)
        if flip:
            orientation.update(cx[i])
            orientation.update(cx[j])
        paths = []
        for order in ((0,1),(1,0)):
            m = TileMapping(clock.mapping,clock,orientation)
            step = router.try_order(order,gates,clock.width,clock.height,arch["magic_states"],m,False)
            paths.append([[k,list(path)] for k,_,path in step])
            if len(step)==2:
                graph.add_edge(i,j)
        traces.append([i,j,paths])
    return len(nx.max_weight_matching(graph, maxcardinality=True)), traces


def place(source, sites, arch, strategy, mapper, router, spec):
    """All CPU and elapsed placement costs, including source parsing, charged by caller."""
    trace = dict(annealed=list(sites), pool=[], index=None)
    if strategy=="stay":
        return sites, trace, 0.
    if strategy not in ("sa","box","fixed","xz"):
        raise ValueError(strategy)
    circuit = qasm2.load(source, custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    depth = circuit.depth(filter_function=lambda op:op.operation.name=="cx")
    layers = mapper.build_phased_connectivity_graph_fast(circuit,include_t=True)
    width = arch["width"]
    scoring = 0.

    def resolve(mapping, graph, board):
        nonlocal scoring
        start = perf_counter()
        seed = flatten(mapping, width)
        trace["annealed"] = list(seed)
        if strategy != "box":
            pairs, cx = dependencies(circuit)
            # Construct a real TileClock for its port and lock methods. No operation
            # is run here. Final lowering independently parses the complete source.
            from run_public_audit import inspect_qasm
            program = inspect_qasm(source)
        for candidate in neighbors(seed):
            boxes = mapper.count_overlapping_fast(coordinates(candidate,width),graph,board)
            score, paths = (0,[]) if strategy=="box" else probe(
                program,board,candidate,router,pairs,cx,strategy=="xz")
            trace["pool"].append(dict(sites=list(candidate), boxes=boxes, matches=score, paths=paths))
        trace["index"] = min(range(len(trace["pool"])),
                             key=lambda k:(trace["pool"][k]["boxes"],-trace["pool"][k]["matches"]))
        chosen = trace["pool"][trace["index"]]
        scoring = perf_counter()-start
        return coordinates(chosen["sites"],width),chosen["boxes"]

    random.seed(spec["seed"])
    np.random.seed(spec["seed"])
    opts = {} if strategy=="sa" else dict(resolve=resolve)
    mapping,cost = mapper.sim_anneal(coordinates(sites,width),layers,arch,False,
        temperature=spec["temperature"],cooling_rate=.1/depth,termination_temp=1/depth,
        timeout=spec["timeout_s"],**opts)
    output = flatten(mapping,width)
    if strategy=="sa":
        trace["annealed"] = list(output)
    trace["cost"] = cost
    return output,trace,scoring
