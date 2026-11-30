#!/usr/bin/env python3
import json
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "reproducibility" / "fez"))

from qiskit import qpy

from common import load_fez


def spread(values):
    return {"count": len(values), "min": min(values), "median": st.median(values), "max": max(values)}


def main(folder, output):
    backend = load_fez()
    target = backend.target
    report = {"backend": backend.name, "dt_ns": backend.dt * 1e9, "qubits": target.num_qubits}
    for name in ("A", "AQ", "AQ2"):
        with open(Path(folder) / (name + ".qpy"), "rb") as stream:
            circuit = qpy.load(stream)[0]
        index = {q: i for i, q in enumerate(circuit.qubits)}
        links, single, measured, used = set(), set(), set(), set()
        for item in circuit.data:
            gate = item.operation.name
            qubits = tuple(index[q] for q in item.qubits)
            if gate == "cz":
                links.add(qubits)
                used.update(qubits)
            elif gate in ("sx", "x"):
                single.add(qubits[0])
                used.add(qubits[0])
            elif gate == "measure":
                measured.add(qubits[0])
                used.add(qubits[0])
        props = target.qubit_properties
        report[name] = {
            "physical_qubits": sorted(used), "links": len(links),
            "cz_error": spread([target["cz"][q].error for q in links]),
            "cz_ns": spread([target["cz"][q].duration * 1e9 for q in links]),
            "sx_error": spread([target["sx"][(q,)].error for q in single]),
            "measure_error": spread([target["measure"][(q,)].error for q in measured]),
            "measure_ns": spread([target["measure"][(q,)].duration * 1e9 for q in measured]),
            "t1_us": spread([props[q].t1 * 1e6 for q in used]),
            "t2_us": spread([props[q].t2 * 1e6 for q in used]),
            "t2_above_2t1": sum(props[q].t2 > 2 * props[q].t1 for q in used)}
    Path(output).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main(*sys.argv[1:3])
