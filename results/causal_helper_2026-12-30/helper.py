"""One live phase decision in the TA clock. No access to solved schedules."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from shutil import copyfile
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from ta_cost.model import TileMapping


def isolated_clock(root):
    """Apply only the local phase hook in a disposable copy. Never edit the base."""
    with TemporaryDirectory() as folder:
        target = Path(folder)
        for name in ("model.py", "profile.json"):
            copyfile(root/"ta_cost"/name, target/name)
        subprocess.run(["git", "apply", str(Path(__file__).with_name("local.patch"))],
                       cwd=target, check=True)
        spec = spec_from_file_location("_live_phase", target/"model.py")
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.TileClock


class LivePhase:
    """Mixin for the isolated clock; call the same native path primitive on disposable maps."""
    def __init__(self, *args, allow_yield, **kwargs):
        super().__init__(*args, **kwargs)
        if any(op["name"] not in {"cx", "sdg", "h", "measure", "id"}
               for op in self.program["operations"]):
            raise ValueError("Outside static phase experiment")
        self.allow_yield = allow_yield
        self.yielded = {}
        self.decisions = []
        self.phase_seconds = 0.
        self.frontier = {}

    def front(self, gates, executable, remaining, mapping):
        self.frontier = executable
        try:
            return super().front(gates, executable, remaining, mapping)
        finally:
            self.frontier = {}

    def path(self, rid, qs, blocked):
        m = TileMapping(self.mapping, self)
        fs = list(self.factories)
        removed = self.router.initialize_to_remove(fs, m)
        if blocked is not None:
            removed.add(blocked)
        route, _ = self.router.route_gate((rid, qs), self.width, self.height, fs, m, removed, False)
        return list(route[0][2]) if route else []

    def choose_sdg(self, op, first):
        start = perf_counter()
        try:
            sid = op["id"]
            if sid in self.yielded:
                # The local zero-duration closure can revisit the same operation.
                return None if self.yielded[sid] == self.now else first
            busy = self.busy_qubits()
            ready = [(i, qs) for i, qs in self.frontier.items()
                     if not busy.intersection(qs) and
                     set(self.program["operations"][self.source_ids[i]]["predecessors"]) <= self.done]
            if len(ready) != 1 or op["qubits"][0] in ready[0][1]:
                return first
            rid, qs = ready[0]
            free = [t for t in self.ports(op["qubits"][0], "Z")
                    if self.free(t, self.now, self.now+1, f"source:{sid}")]
            probes = []
            chosen = first
            for tile in free:
                path = self.path(rid, qs, tile)
                probes.append([tile, path])
                if path:
                    chosen = tile
                    break
            else:
                if self.allow_yield:
                    path = self.path(rid, qs, None)
                    probes.append([None, path])
                    if path:
                        self.yielded[sid] = self.now
                        chosen = None
            self.decisions.append(dict(time=self.now, prefix=len(self.events), phase=sid,
                                       cx=self.source_ids[rid], free=free, probes=probes, chosen=chosen))
            return chosen
        finally:
            self.phase_seconds += perf_counter() - start
