"""Cross-check the census by cuts in the actual grid, without the route enumerator."""
from collections import Counter
from copy import deepcopy
import json
import lzma
from pathlib import Path
import sys

import networkx as nx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import closeout as check


@pytest.fixture(scope="module")
def evidence():
    with lzma.open(check.HERE / "records.json.xz", "rt") as f:
        data = json.load(f)
    return data, check.inputs()[3:]


def test_replay(evidence):
    data, params = evidence
    check.verify(data, *params)


def test_cut_and_orientation(evidence):
    data, (program, cx, _, _) = evidence
    # The only reachable contact of each data site for each axis.
    board = check.ARCH
    assert board["width"] == board["height"] == 5
    g = nx.convert_node_labels_to_integers(nx.grid_2d_graph(5, 5), ordering="sorted")
    g.remove_nodes_from(board["magic_states"])
    contacts = {}
    for v in board["alg_qubits"]:
        left_right = [t for t in g[v] if abs(v-t) == 1]
        up_down = [t for t in g[v] if abs(v-t) == 5]
        assert len(left_right) == len(up_down) == 1
        contacts[v] = [left_right[0], up_down[0]]
    g.remove_nodes_from(board["alg_qubits"])
    assert nx.is_forest(g)
    g.remove_node(12)
    assert all(not nx.has_path(g, v, w) for v in (7,11,13,17) for w in (7,11,13,17) if v != w)
    assert [list(gate.values()) for gate in cx.values()] == [[1,0],[1,0],[0,1],[0,1]]
    counts = Counter()
    for row in data["rows"]:
        sites = row["sites"]
        locks = {}
        for k, i in enumerate(check.IDS):
            a, b = (sites[q] for q in program["operations"][i]["qubits"])
            x, y = contacts[a][k//2], contacts[b][k//2]
            locks[i] = [x] if x == y else [x, 12, y]
            assert row["exact"]["paths"][k] == [locks[i]]
        if set(contacts[sites[0]]).isdisjoint(contacts[sites[1]]):
            # Even a paid rotation can't connect opposite corners without tile 12.
            for a, b in (sites[:2], sites[2:]):
                assert set(contacts[a]).isdisjoint(contacts[b])
            lower = 8
        else:
            # The first two or last two CX must serialize. Any rotation on a wire
            # would cost at least 2 + 2 + 3, so it cannot beat six.
            assert 12 in set(locks[8]) & set(locks[9]) or 12 in set(locks[20]) & set(locks[21])
            lower = 6
        assert row["exact"]["steps"] == row["trial"]["clock"]["time_step"] == lower
        for i, j, orders in row["probes"]:
            fit = set(locks[i]).isdisjoint(locks[j])
            assert all(len(step) == (2 if fit else 1) for step in orders)
        assert row["scmr_slots"] == 4
        counts[lower] += 1
    assert counts == {6:16, 8:8}


def test_cross_wave_matching_does_not_prove_four():
    assert check.optimum({(8, 21), (9, 20)})["steps"] == 6
    assert check.optimum({(8, 9), (20, 21)})["steps"] == 4
    assert check.optimum(set())["steps"] == 8


@pytest.mark.parametrize("error", ["map", "paths", "probe", "time", "unknown", "unit", "measurement"])
def test_reject_corruption(evidence, error):
    data, params = evidence
    damaged = deepcopy(data)
    row = damaged["rows"][0]
    if error == "map":
        row["sites"].reverse()
    elif error == "paths":
        row["exact"]["paths"][0] = [[1]]
    elif error == "probe":
        row["probes"][0][2][0].clear()
    elif error == "time":
        row["trial"]["timing"]["total_cpu_s"] = 11
    elif error == "unknown":
        row["unknown"]["qec_rounds"] = 6
    elif error == "unit":
        row["unit"]["schedule_sha256"] = ""
    else:
        events = row["trial"]["clock"]["events"]
        events.remove(next(e for e in events if e["action"] == "measure"))
    with pytest.raises((ValueError, AssertionError)):
        check.verify(damaged, *params)
