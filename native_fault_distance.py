"""Exact small-fault structural certificates for a declared ideal Clifford domain.

Known binary Pauli propagation and syndrome collisions, not a scheduler or a
decoder. Does not construct noise channels, DEMs, samplers, or probabilities.
The certificate concerns the declared local-fault support and measured basis.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from itertools import combinations, product

import stim


PROFILE = {
    "id": "local_pauli_support_all_tick_sites_v1",
    "one_qubit_after": ["R", "RX", "H", "X", "Y", "Z"],
    "one_qubit_faults": ["X", "Y", "Z"],
    "two_qubit_after": ["CX", "CZ"],
    "two_qubit_faults": "All15 nonidentity tensor-Pauli products, one gate location per fault",
    "measurement_faults": "One reported-bit flip per M/MX target, no post-measurement state fault",
    "tick_faults": "X/Y/Z after every TICK at every declared physical site; active and idle sites included",
    "weight": "Number of elementary local faults, not Pauli weight, probability or decoder failures",
    "probabilities": None,
    "noise_circuit": None,
    "dem": None,
    "qec_rounds_per_tick": None,
    "scope": "Independent gate/preparation/report faults and between-moment Pauli faults. No leakage, crosstalk, correlated multi-location faults or magic states.",
}
IGNORED = {"QUBIT_COORDS", "SHIFT_COORDS", "DETECTOR", "OBSERVABLE_INCLUDE"}


@dataclass(frozen=True)
class Fault:
    instruction: int
    kind: str
    qubits: tuple[int, ...]
    paulis: str = ""
    measurement_index: int | None = None


def read_circuit(circuit):
    """Preserve every operation; reject unsupported/noisy/classical instructions."""
    instructions = list(circuit.flattened())
    rows = [[] for _ in range(circuit.num_observables)]
    detectors = []
    count = 0
    for index, inst in enumerate(instructions):
        name = inst.name
        targets = inst.targets_copy()
        if name in ("DETECTOR", "OBSERVABLE_INCLUDE"):
            row = set()
            for target in targets:
                if not target.is_measurement_record_target:
                    raise ValueError("Only measurement-record annotations supported")
                absolute = count + target.value
                if absolute < 0 or absolute >= count:
                    raise ValueError("Invalid measurement-record dependency")
                row.symmetric_difference_update({absolute})
            if name == "DETECTOR":
                detectors.append(sorted(row))
            else:
                obs_id = int(inst.gate_args_copy()[0])
                rows[obs_id] = sorted(set(rows[obs_id]) ^ row)
        elif name in IGNORED or name == "TICK":
            continue
        elif name in {"R", "RX", "H", "X", "Y", "Z", "CX", "CZ", "M", "MX"}:
            if inst.gate_args_copy() or any(not t.is_qubit_target for t in targets):
                raise ValueError("No noisy or classical-control gate qualification")
            if name in ("CX", "CZ") and len(targets) % 2:
                raise ValueError("Incomplete two-qubit gate")
            if name not in ("M", "MX") and len({t.value for t in targets}) != len(targets):
                # Stim permits sequential overlapping gates in one instruction.
                # Our qualified compiler emits disjoint bulk layers; reject the
                # other domain instead of misplacing an after-subgate fault.
                raise ValueError("Non-disjoint bulk gates require subgate fault locations")
            if name in ("M", "MX"):
                count += len(targets)
        else:
            raise ValueError(f"Unsupported physical instruction at{index}: {name}")
    if count != circuit.num_measurements or len(detectors) != circuit.num_detectors:
        raise ValueError("Incomplete physical record inventory")
    # Low bits are the complete observable basis, high bits the detector syndrome.
    masks = [0] * count
    for bit, row in enumerate(rows + detectors):
        for measurement in row:
            masks[measurement] ^= 1 << bit
    return instructions, rows, detectors, masks


def local_faults(circuit, *, crosscheck_ticks=()):
    """Enumerate every declared fault with an exact detector+observable flip mask.

    Reverse propagation keeps only two binary sensitivities per physical site.
    All15 correlated two-qubit Pauli faults stay single elementary locations.
    Optional independent Stim region checks use no sampler or DEM conversion.
    """
    instructions, obs, dets, masks = read_circuit(circuit)
    sx = [0] * circuit.num_qubits
    sz = [0] * circuit.num_qubits
    measurement = len(masks)
    tick = circuit.num_ticks - 1
    selected = sorted(set(crosscheck_ticks))
    filters = ["L"] + [f"D{i}" for i in sorted({0, max(0, len(dets) // 2), len(dets) - 1}) if i >= 0 and dets]
    regions = circuit.detecting_regions(targets=filters, ticks=selected) if selected else {}
    for index in range(len(instructions) - 1, -1, -1):
        inst = instructions[index]
        name = inst.name
        if name in IGNORED:
            continue
        qs = [target.value for target in inst.targets_copy()]
        if name == "TICK":
            if tick in selected:
                for target, times in regions.items():
                    bit = target.val if target.is_logical_observable_id() else len(obs) + target.val
                    region = times.get(tick)
                    for q in range(circuit.num_qubits):
                        pauli = region[q] if region is not None else 0
                        if (sx[q] >> bit & 1) != int(pauli in (2, 3)):
                            raise AssertionError("Independent Stim X-sensitivity differs")
                        if (sz[q] >> bit & 1) != int(pauli in (1, 2)):
                            raise AssertionError("Independent Stim Z-sensitivity differs")
            for q in range(circuit.num_qubits):
                for pauli, value in (("X", sx[q]), ("Y", sx[q] ^ sz[q]), ("Z", sz[q])):
                    yield Fault(index, "tick_site", (q,), pauli), value
            tick -= 1
        elif name in ("CX", "CZ"):
            for c, t in zip(qs[::2], qs[1::2]):
                values = [{"I": 0, "X": sx[q], "Y": sx[q] ^ sz[q], "Z": sz[q]} for q in (c, t)]
                for a, b in product("IXYZ", repeat=2):
                    if a != "I" or b != "I":
                        yield Fault(index, "after_gate", (c, t), a + b), values[0][a] ^ values[1][b]
            for c, t in zip(qs[::2], qs[1::2]):
                if name == "CX":
                    sx[c] ^= sx[t]
                    sz[t] ^= sz[c]
                else:
                    sx[c] ^= sz[t]
                    sx[t] ^= sz[c]
        elif name in ("M", "MX"):
            measurement -= len(qs)
            for offset, q in enumerate(qs):
                value = masks[measurement + offset]
                yield Fault(index, "measurement_report", (q,), measurement_index=measurement + offset), value
                if name == "M":
                    sx[q] ^= value
                else:
                    sz[q] ^= value
        else:
            for q in qs:
                for pauli, value in (("X", sx[q]), ("Y", sx[q] ^ sz[q]), ("Z", sz[q])):
                    yield Fault(index, "after_gate", (q,), pauli), value
            if name in ("R", "RX"):
                for q in qs:
                    sx[q] = sz[q] = 0
            elif name == "H":
                for q in qs:
                    sx[q], sz[q] = sz[q], sx[q]
            # Conjugation by an ideal Pauli changes no binary sensitivities.
    if measurement or tick != -1:
        raise AssertionError("Incomplete reverse scan")


def forward_signature(circuit, faults):
    """Independent forward Pauli-frame replay of a concrete small-fault witness."""
    instructions, obs, dets, _ = read_circuit(circuit)
    by_instruction = {}
    for fault in faults:
        by_instruction.setdefault(fault.instruction, []).append(fault)
    x = [0] * circuit.num_qubits
    z = [0] * circuit.num_qubits
    measured = []
    for index, inst in enumerate(instructions):
        name = inst.name
        if name in IGNORED:
            continue
        qs = [t.value for t in inst.targets_copy()]
        if name in ("R", "RX"):
            for q in qs:
                x[q] = z[q] = 0
        elif name == "H":
            for q in qs:
                x[q], z[q] = z[q], x[q]
        elif name in ("CX", "CZ"):
            for c, t in zip(qs[::2], qs[1::2]):
                if name == "CX":
                    x[t] ^= x[c]
                    z[c] ^= z[t]
                else:
                    z[t] ^= x[c]
                    z[c] ^= x[t]
        elif name in ("M", "MX"):
            measured.extend(x[q] if name == "M" else z[q] for q in qs)
        for fault in by_instruction.get(index, []):
            if fault.kind == "measurement_report":
                measured[fault.measurement_index] ^= 1
            else:
                for q, pauli in zip(fault.qubits, fault.paulis):
                    x[q] ^= int(pauli in ("X", "Y"))
                    z[q] ^= int(pauli in ("Z", "Y"))
    return sum((sum(measured[m] for m in row) % 2) << bit for bit, row in enumerate(obs + dets))


def certify(circuit, *, crosscheck_ticks=()):
    """Exhaust all single faults and all weight-two syndrome collisions.

    A weight-three readout witness caps the distance when no weight1/2 event
    is possible. If no witness is found, return only a lower bound, never d=3.
    """
    instructions, obs, dets, _ = read_circuit(circuit)
    nobs = len(obs)
    logical_mask = (1 << nobs) - 1
    catalog = {}
    counts = Counter()
    final = []
    last_tick = max((i for i, inst in enumerate(instructions) if inst.name == "TICK"), default=-1)
    for fault, signature in local_faults(circuit, crosscheck_ticks=crosscheck_ticks):
        counts[fault.kind] += 1
        if signature in catalog:
            catalog[signature]["multiplicity"] += 1
        else:
            catalog[signature] = dict(multiplicity=1, example=asdict(fault))
        if fault.kind == "measurement_report" and fault.instruction > last_tick:
            final.append((fault, signature))
    singles = None
    pairs = None
    syndrome_classes = {}
    for signature, row in sorted(catalog.items()):
        syndrome, logical = signature >> nobs, signature & logical_mask
        if not syndrome and logical and singles is None:
            singles = [Fault(**{**row["example"], "qubits": tuple(row["example"]["qubits"])})]
        previous = syndrome_classes.get(syndrome)
        if previous is not None and (previous[0] & logical_mask) != logical and pairs is None:
            pairs = [Fault(**{**example, "qubits": tuple(example["qubits"])}) for example in (previous[1], row["example"])]
        syndrome_classes.setdefault(syndrome, (signature, row["example"]))
    witnesses = {}
    if singles is None and pairs is None:
        # At most36 final data outcomes in the declared complete4-qubit source.
        for triple in combinations(final, 3):
            signature = triple[0][1] ^ triple[1][1] ^ triple[2][1]
            if signature >> nobs == 0 and signature & logical_mask:
                for bit in range(nobs):
                    if signature >> bit & 1 and bit not in witnesses:
                        witnesses[bit] = [item[0] for item in triple]
                if len(witnesses) == nobs:
                    break
    minimum = singles or pairs or next(iter(witnesses.values()), None)
    checked = []
    for witness in ([minimum] if minimum else []) + list(witnesses.values()):
        value = forward_signature(circuit, witness)
        if value >> nobs or not value & logical_mask:
            raise AssertionError("Independent forward witness is not undetected-logical")
        checked.append(dict(faults=[asdict(f) for f in witness], detector_flips=0,
                            observable_flip_mask=value & logical_mask))
    distance = 1 if singles else 2 if pairs else 3 if witnesses else None
    result = dict(fault_channels=sum(counts.values()), channels_by_kind=dict(counts),
                  signature_classes=len(catalog), zero_signature_channels=catalog.get(0, {}).get("multiplicity", 0),
                  detector_syndrome_classes=len(syndrome_classes), detectors=len(dets), observables=nobs,
                  weight1_undetected_logical=singles is not None, weight2_undetected_logical=pairs is not None,
                  lower_bound=distance if distance in (1, 2) else 3,
                  upper_bound=distance, exact_distance_in_declared_fault_set=distance,
                  witness_by_observable={str(bit): [asdict(f) for f in w] for bit, w in witnesses.items()},
                  independent_forward_witness_checks=checked, independent_stim_region_ticks=list(crosscheck_ticks),
                  all_pair_combinations_covered_by_syndrome_equality=True, new_shots=0,
                  scope="Declared basis/local-fault support only. No decoder, probability, DEM or full arbitrary-input FT theorem.")
    # Grouped raw data retain every signature and multiplicity; all locations can
    # be regenerated from the frozen circuit and this exact enumerator.
    rows = [dict(signature_hex=hex(signature), **row) for signature, row in sorted(catalog.items())]
    return result, rows
