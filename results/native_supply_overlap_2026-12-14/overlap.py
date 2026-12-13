"""Prospective preparation at CNOT launch, on the existing cold factory tiles."""
from ta_cost.model import PROFILE, TileClock

EARLY = dict(PROFILE, id="ta_cx_launch_2026-12-14",
             magic_supply="Cold sites. Additional demand check at launch of a direct sole CX parent. "
                          "Count outstanding single-parent T/TDG in source order; original inventory, "
                          "free-site selection, preparation, holding and consumption rules.",
             policy="Original criticality, enumeration/SA and readiness. Only preparation release changes.")


class SupplyClock(TileClock):
    """A preparation can overlap an already chosen CX. No data gate is released early."""
    def __init__(self, *args, mode, **kwargs):
        super().__init__(*args, **kwargs)
        if mode not in ('demand', 'overlap'):
            raise ValueError('Unknown supply policy')
        self.mode = mode
        self.orders = []
        self.parents = {}
        for rid, sid in enumerate(self.source_ids):
            op = self.program['operations'][sid]
            if op['name'] not in ('t', 'tdg'):
                continue
            # Narrow admission domain. No predicted guards or cancellable magic demand.
            pred = op['predecessors']
            if (len(pred) != 1 or self.program['operations'][pred[0]]['name'] != 'cx'
                    or op['clbits'] or op.get('condition') is not None):
                raise ValueError('Requires unconditional T/TDG with one direct CX parent')
            self.parents[rid] = pred[0]

    def request(self, ready, phase):
        ids = [rid for rid in ready if rid in self.parents]
        if not ids:
            return
        before = len(self.events)
        super().demand_supply(ready)
        for e in self.events[before:]:
            self.orders.append(dict(trigger=phase, time=self.now, owner=e['owner'],
                                    factory=e['factory'], requested=ids,
                                    parents=sorted({self.parents[i] for i in ids})))

    def demand_supply(self, ready):
        self.request(ready, 'ready')

    def launch(self, step):
        super().launch(step)
        if self.mode == 'overlap':
            launched = {self.source_ids[i] for i, _, _ in step}
            if launched.intersection(self.parents.values()):
                # Include earlier unserved demand so it is not counted as spare stock.
                outstanding = {i: self.program['routing_gates'][i] for i, cx in self.parents.items()
                               if cx in self.started and self.source_ids[i] not in self.started}
                self.request(outstanding, 'cx_launch')

    def record(self):
        record = super().record()
        if self.mode == 'overlap':
            record.update(profile=EARLY['id'], time_profile=EARLY)
        return record
