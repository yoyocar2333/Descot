"""Completion guard checks, including the two real capped peer-model returns."""
from pathlib import Path
from types import SimpleNamespace as NS
import json
import unittest

from replay import require_complete


def operation(gid, start, end):
    return NS(kind="cx", gate_id=gid, tick_start=start, tick_end=end)


class CompletionTests(unittest.TestCase):
    def setUp(self):
        self.circuit=NS(routable_ops={0:NS(predecessors=()),1:NS(predecessors=(0,))})

    def test_accepts_complete_dependency_order(self):
        r=NS(op_records=[operation(0,0,1),operation(1,1,2)],total_ticks=2)
        self.assertTrue(require_complete(self.circuit,r)["complete"])

    def test_missing_capped_result_is_rejected(self):
        r=NS(op_records=[operation(0,0,1)],total_ticks=42)
        with self.assertRaisesRegex(ValueError,"Incomplete parsed DAG"):
            require_complete(self.circuit,r)

    def test_duplicate_gate_is_rejected(self):
        r=NS(op_records=[operation(0,0,1),operation(0,1,2),operation(1,2,3)],total_ticks=3)
        with self.assertRaises(ValueError):require_complete(self.circuit,r)

    def test_dependency_overlap_is_rejected(self):
        r=NS(op_records=[operation(0,0,3),operation(1,1,2)],total_ticks=3)
        with self.assertRaises(ValueError):require_complete(self.circuit,r)

    def test_actual_two_capped_returns_are_rejected(self):
        here=Path(__file__).resolve().parent
        source=here/'materialized_source'
        import sys
        sys.path.insert(0,str(source/'clean'))
        from preprocessor import parse_qasm_file,preprocess_circuit
        for name,expected_completed,expected_total in [('parallel_t_n8',45,64),('mixed_dense_n16',77,80)]:
            c=preprocess_circuit(*parse_qasm_file(source/f'clean/benchmarks/{name}.qasm'))
            v=json.loads((here/'raw'/f'{name}_current_pure2_compact.json').read_text())
            r=NS(total_ticks=v['total_ticks'],op_records=[NS(**x) for x in v['op_records']])
            self.assertEqual(sum(e.kind in {'cx','t','tdg'} for e in r.op_records),expected_completed)
            self.assertEqual(len(c.routable_ops),expected_total)
            with self.assertRaises(ValueError):require_complete(c,r)


if __name__=='__main__':unittest.main()
