#!/usr/bin/env python3
"""Check the engine 0.2.0 public benchmark receipts.

``--mode frozen`` (the default) is the bit-exact check. It recomputes each
published-channel ideal and raw expectation from the stored histogram in
``frozen_raw_counts.jsonl`` and compares that value with the receipt. The same
input therefore gives the same result on every CPU. A fresh Stim or Aer draw
is not part of that claim: those samplers are not bit-stable across
architectures.

``--mode resample`` does not read ``frozen_raw_counts.jsonl``. It builds the
circuit again and draws shots with Qiskit Aer or Stim at the receipt seed.
On the machine that regenerated the frozen file, that draw can match the
stored histogram exactly. On another CPU the same seed can move by a fraction
of a standard error. A raw expectation passes when it lies within 3.5
standard errors of the receipt value. The standard error is
``sqrt((1 - raw^2) / shots)`` for a mean of ±1 outcomes. The noiseless ideal
stays exact.

Weighted energies are recomputed with ``znepro.MitigationResult``. Archived
device-class receipts are checked arithmetically: their histograms were drawn
from a channel that is not in this file.

Requires ``znepro>=1.1.0``. Resampling also requires ``qiskit-aer`` and
``stim``. The frozen histograms were regenerated on macOS arm64 with
qiskit 2.6.2, qiskit-aer 0.18.2, and stim 1.16.0, and they match the receipts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RECEIPTS = ROOT / "benchmarks" / "v0.2.0" / "v020_public_receipts.jsonl"
FROZEN_EXPECTATIONS = ROOT / "benchmarks" / "v0.2.0" / "frozen_raw_expectations.json"
FROZEN_SCHEMA = "znepro.v020.frozen_canonical_inputs.v1"
PUBLISHED_CHANNEL = "published_depolarizing_v1"

# Published benchmark channel. These rates are not a vendor calibration dump.
NOISE = {
    "ibm_fez": {"p1": 3.0e-4, "p2": 3.5e-3, "p01": 0.008, "p10": 0.016, "register": 156},
    "ibm_kingston": {"p1": 2.5e-4, "p2": 3.0e-3, "p01": 0.007, "p10": 0.014, "register": 156},
    "ibm_kyiv": {"p1": 3.2e-4, "p2": 9.6e-3, "p01": 0.012, "p10": 0.028, "register": 127},
    "quera_neutral_atom": {"p1": 2.0e-4, "p2": 5.0e-3, "p01": 0.002, "p10": 0.008, "register": 256},
    "Cepheus-1-108Q": {"p1": 1.2e-3, "p2": 1.6e-2, "p01": 0.012, "p10": 0.045, "register": 108},
    "Aspen-M-3": {"p1": 1.8e-3, "p2": 2.8e-2, "p01": 0.018, "p10": 0.055, "register": 80},
}


def header(n_qubits: int) -> list[str]:
    return [
        "OPENQASM 2.0;",
        'include "qelib1.inc";',
        f"qreg q[{n_qubits}];",
        f"creg c[{n_qubits}];",
    ]


def measures(n_qubits: int) -> list[str]:
    return [f"measure q[{qubit}] -> c[{qubit}];" for qubit in range(n_qubits)]


def parse_gates(qasm: str) -> list[tuple[str, tuple[int, ...], float | None]]:
    pattern = re.compile(r"^(?P<name>[a-z][a-z0-9]*)(?:\((?P<angle>[^)]*)\))?\s+(?P<args>[^;]+);$", re.IGNORECASE)
    gates = []
    for raw in qasm.splitlines():
        line = raw.strip()
        if not line or line.startswith(("OPENQASM", "include", "qreg", "creg", "measure", "barrier")):
            continue
        match = pattern.match(line)
        if match is None:
            continue
        qubits = tuple(int(value) for value in re.findall(r"q\[(\d+)\]", match.group("args")))
        angle = None if match.group("angle") is None else float(match.group("angle"))
        gates.append((match.group("name").lower(), qubits, angle))
    return gates


def z_expectation(counts: dict[str, int], observable: str) -> float:
    total = sum(counts.values())
    qubits = [int(token[1:]) for token in observable.split()]
    accumulator = 0.0
    for bitstring, shots in counts.items():
        sign = 1.0
        for qubit in qubits:
            if bitstring[qubit] == "1":
                sign = -sign
        accumulator += sign * shots
    return accumulator / total


def apply_readout(counts: dict[str, int], p01: float, p10: float, seed: int) -> dict[str, int]:
    if p01 == 0 and p10 == 0:
        return dict(counts)
    rng = random.Random(seed)
    folded: dict[str, int] = {}
    for bitstring, shots in counts.items():
        for _ in range(int(shots)):
            chars = list(bitstring)
            for index, bit in enumerate(chars):
                probability = p01 if bit == "0" else p10
                if probability > 0 and rng.random() < probability:
                    chars[index] = "1" if bit == "0" else "0"
            text = "".join(chars)
            folded[text] = folded.get(text, 0) + 1
    return folded


def _stim_pauli(observable: str, n_qubits: int) -> str:
    letters = ["I"] * n_qubits
    for token in observable.split():
        letters[int(token[1:])] = token[0].upper()
    return "".join(letters)


def _append_ecr(circuit, qubits: tuple[int, int]) -> None:
    control, target = qubits
    for name, args in (
        ("S", [control]),
        ("S_DAG", [target]),
        ("H", [target]),
        ("S_DAG", [target]),
        ("CX", [control, target]),
        ("X", [control]),
    ):
        circuit.append(name, args)


def stim_sample(qasm: str, observable: str, noise: dict, shots: int, seed: int) -> tuple[float, dict[str, int]]:
    import stim

    declared = re.search(r"qreg q\[(\d+)\]", qasm)
    n_qubits = int(declared.group(1)) if declared else 0
    noiseless = stim.Circuit()
    noisy = stim.Circuit()
    names = {"h": "H", "s": "S", "sdg": "S_DAG", "x": "X", "sx": "SQRT_X", "cx": "CX", "cz": "CZ"}
    for name, qubits, _angle in parse_gates(qasm):
        if name == "ecr" and len(qubits) == 2:
            _append_ecr(noiseless, qubits)
            _append_ecr(noisy, qubits)
            noisy.append("DEPOLARIZE2", list(qubits), noise["p2"])
            continue
        stim_name = names.get(name)
        if stim_name is None:
            raise ValueError(f"stim cannot compile {name}")
        noiseless.append(stim_name, list(qubits))
        noisy.append(stim_name, list(qubits))
        if len(qubits) == 1:
            noisy.append("DEPOLARIZE1", list(qubits), noise["p1"])
        elif len(qubits) == 2:
            noisy.append("DEPOLARIZE2", list(qubits), noise["p2"])
    simulator = stim.TableauSimulator()
    simulator.do(noiseless)
    ideal = float(simulator.peek_observable_expectation(stim.PauliString(_stim_pauli(observable, n_qubits))))
    noisy.append("M", list(range(n_qubits)))
    samples = noisy.compile_sampler(seed=seed).sample(shots)
    counts: dict[str, int] = {}
    for row in samples:
        text = "".join("1" if flag else "0" for flag in row)
        counts[text] = counts.get(text, 0) + 1
    counts = apply_readout(counts, noise["p01"], noise["p10"], seed + 91)
    return ideal, counts


def aer_sample(qasm: str, observable: str, noise: dict, shots: int, seed: int) -> tuple[float, dict[str, int]]:
    from qiskit.qasm2 import loads
    from qiskit.quantum_info import SparsePauliOp, Statevector
    from qiskit_aer import AerSimulator
    from qiskit_aer.noise import NoiseModel, ReadoutError, depolarizing_error

    circuit = loads(qasm)
    n_qubits = circuit.num_qubits
    factors = [int(token[1:]) for token in observable.split()]
    operator = SparsePauliOp.from_sparse_list([("Z" * len(factors), factors, 1.0)], num_qubits=n_qubits)
    ideal = float(Statevector.from_instruction(circuit.remove_final_measurements(inplace=False)).expectation_value(operator).real)
    model = NoiseModel()
    for qubit in range(n_qubits):
        model.add_quantum_error(depolarizing_error(noise["p1"], 1), ["h", "s", "sdg", "sx", "x", "rx", "ry", "rz"], [qubit])
        model.add_readout_error(ReadoutError([[1 - noise["p01"], noise["p01"]], [noise["p10"], 1 - noise["p10"]]]), [qubit])
    pairs = set()
    for name, qubits, _angle in parse_gates(qasm):
        if name in {"cx", "cz", "ecr"} and len(qubits) == 2:
            pairs.add(tuple(sorted(qubits)))
    for left, right in pairs:
        model.add_quantum_error(depolarizing_error(noise["p2"], 2), ["cx", "cz", "ecr"], [left, right])
    simulator = AerSimulator(noise_model=model, seed_simulator=seed, method="automatic")
    raw_counts = simulator.run(circuit, shots=shots).result().get_counts()
    counts: dict[str, int] = {}
    for key, value in raw_counts.items():
        bitstring = str(key).replace(" ", "")[::-1]
        counts[bitstring] = counts.get(bitstring, 0) + int(value)
    return ideal, counts


def scale_noise(noise: dict, factor: float) -> dict:
    scaled = dict(noise)
    for key in ("p1", "p2", "p01", "p10"):
        scaled[key] = min(0.45, noise[key] * factor)
    return scaled


def kicked_ising(n_qubits: int, depth: int) -> tuple[str, str]:
    lines = header(n_qubits)
    for _step in range(depth):
        for qubit in range(n_qubits):
            lines.append(f"s q[{qubit}];")
        for qubit in range(0, n_qubits - 1, 2):
            lines.append(f"cz q[{qubit}],q[{qubit + 1}];")
        for qubit in range(1, n_qubits - 1, 2):
            lines.append(f"cz q[{qubit}],q[{qubit + 1}];")
    lines.extend(measures(n_qubits))
    return "\n".join(lines) + "\n", f"Z{n_qubits - 1}"


def ecr_brick(n_qubits: int, depth: int) -> tuple[str, str]:
    lines = header(n_qubits)
    for _layer in range(depth):
        for qubit in range(0, n_qubits - 1, 2):
            lines.append(f"ecr q[{qubit}],q[{qubit + 1}];")
    lines.extend(measures(n_qubits))
    control = n_qubits - 2 if n_qubits % 2 == 0 else n_qubits - 3
    return "\n".join(lines) + "\n", f"Z{control}"


def ghz(n_qubits: int) -> tuple[str, str]:
    lines = header(n_qubits)
    lines.append("h q[0];")
    for qubit in range(n_qubits - 1):
        lines.append(f"cx q[{qubit}],q[{qubit + 1}];")
    lines.extend(measures(n_qubits))
    return "\n".join(lines) + "\n", f"Z0 Z{n_qubits - 1}"


def null_circuit(n_qubits: int) -> tuple[str, str]:
    lines = header(n_qubits)
    for qubit in range(n_qubits):
        lines.append(f"h q[{qubit}];")
    lines.extend(measures(n_qubits))
    return "\n".join(lines) + "\n", "Z0 Z1"


def partial_chain(n_qubits: int, target: float) -> tuple[str, str]:
    lines = header(n_qubits)
    lines.append(f"ry({math.acos(target)}) q[0];")
    for qubit in range(n_qubits - 1):
        lines.append(f"cx q[{qubit}],q[{qubit + 1}];")
    lines.extend(measures(n_qubits))
    return "\n".join(lines) + "\n", "Z0"


def w_lines(n_qubits: int) -> list[str]:
    lines = ["x q[0];"]
    for index in range(n_qubits - 1):
        theta = 2 * math.acos(math.sqrt(1 / (n_qubits - index)))
        target = index + 1
        lines.extend(
            [
                f"ry({theta / 2}) q[{target}];",
                f"cx q[{index}],q[{target}];",
                f"ry({-theta / 2}) q[{target}];",
                f"cx q[{index}],q[{target}];",
                f"cx q[{target}],q[{index}];",
            ]
        )
    return lines


def w_state(n_qubits: int) -> tuple[str, str]:
    lines = header(n_qubits)
    lines.extend(w_lines(n_qubits))
    lines.extend(measures(n_qubits))
    return "\n".join(lines) + "\n", "Z0"


def chemistry(kind: str) -> tuple[str, str, list[str], list[float]]:
    if kind == "h2":
        theta = math.acos(0.55)
        lines = header(4)
        lines.extend(["x q[0];", "x q[1];", f"ry({theta}) q[2];", "cx q[2],q[3];", "cx q[1],q[3];", "ry(0.35) q[3];"])
        terms = [f"Z{q}" for q in range(4)]
        for left in range(4):
            for right in range(left + 1, 4):
                terms.append(f"Z{left} Z{right}")
        for skip in range(4):
            terms.append(" ".join(f"Z{q}" for q in range(4) if q != skip))
        terms.append("Z0 Z1 Z2 Z3")
        coeffs = [0.18, 0.18, -0.22, -0.22, 0.17, 0.16, 0.16, 0.17, 0.12, 0.12, 0.05, 0.05, 0.04, 0.04, 0.03]
        primary = "Z2"
    elif kind == "tfim":
        theta = math.acos(0.55)
        lines = header(8)
        for qubit in range(8):
            lines.append(f"ry({theta}) q[{qubit}];")
        for qubit in range(7):
            lines.append(f"cz q[{qubit}],q[{qubit + 1}];")
        lines.append("rx(0.15) q[3];")
        terms = [f"Z{q}" for q in range(8)]
        coeffs = [0.5] * 8
        for qubit in range(7):
            terms.append(f"Z{qubit} Z{qubit + 1}")
            coeffs.append(-0.35)
        primary = "Z0"
    else:
        theta = math.acos(0.62)
        lines = header(6)
        lines.extend(["x q[0];", "x q[1];"])
        for qubit in range(2, 6):
            lines.append(f"ry({theta}) q[{qubit}];")
        for qubit in range(5):
            lines.append(f"cz q[{qubit}],q[{qubit + 1}];")
        lines.append("rx(0.12) q[4];")
        terms = [f"Z{q}" for q in range(6)]
        coeffs = [0.2 * ((-1) ** index) for index in range(6)]
        for qubit in range(5):
            terms.append(f"Z{qubit} Z{qubit + 1}")
            coeffs.append(0.15 if qubit % 2 == 0 else -0.1)
        for qubit in range(4):
            terms.append(f"Z{qubit} Z{qubit + 2}")
            coeffs.append(0.05)
        primary = "Z2"
    lines.extend(measures(int(re.search(r"qreg q\[(\d+)\]", "\n".join(lines)).group(1))))
    return "\n".join(lines) + "\n", primary, terms, coeffs


def rebuild(row: dict) -> tuple[str, str]:
    family = row["circuit_family"]
    width = int(row["num_qubits"])
    if family == "kicked_ising":
        return kicked_ising(width, int(row["depth"]))
    if family == "ecr_brick":
        return ecr_brick(width, int(row["depth"]))
    if family == "chemistry":
        qasm, primary, _terms, _coeffs = chemistry(row["chemistry_kind"])
        return qasm, primary
    if family == "w_state":
        return w_state(width)
    if family == "partial_chain":
        return partial_chain(width, float(row["partial_target"]))
    if family == "null_product":
        return null_circuit(width)
    if family == "ghz":
        return ghz(width)
    raise ValueError(f"unsupported circuit family {family}")


def load_rows(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def fail(label: str, message: str) -> None:
    raise SystemExit(f"{label}: {message}")


def check_arithmetic(row: dict) -> None:
    label = row["label"]
    if row.get("engine_version") != "0.2.0":
        fail(label, "engine_version is not 0.2.0")
    if row.get("simulator_oracle") not in {"qiskit_aer", "stim"}:
        fail(label, "simulator_oracle is not qiskit_aer or stim")
    if not str(row.get("job_id", "")).startswith("task-"):
        fail(label, "job_id is not a task id")
    if row.get("shot_overhead") != 1:
        fail(label, "shot overhead is not 1")
    if row["device_profile"] not in NOISE:
        fail(label, "unknown device profile")
    if int(row["register_width"]) != NOISE[row["device_profile"]]["register"]:
        fail(label, "register width does not match the profile")
    if int(row["num_qubits"]) > int(row["register_width"]):
        fail(label, "active width exceeds the register")
    ideal = float(row["ideal"])
    raw = float(row["raw_expectation"])
    mitigated = float(row["mitigated_expectation"])
    if abs(mitigated) > 1.0 + 1e-9:
        fail(label, f"mitigated expectation {mitigated} is outside [-1, 1]")
    if abs(abs(raw - ideal) - float(row["raw_abs_err"])) > 1e-9:
        fail(label, "raw absolute error does not match")
    if abs(abs(mitigated - ideal) - float(row["mitigated_abs_err"])) > 1e-9:
        fail(label, "mitigated absolute error does not match")
    if row["card"] == "off" and row["calibration_applied"] is not False:
        fail(label, "card-off receipt applied a calibration")
    if row["card"] == "on" and row["calibration_applied"] is not True:
        fail(label, "card-on receipt did not apply a calibration")
    if row["category"] == "chemistry":
        check_energy(row)
    if row["category"] == "null_signal" and abs(ideal) > 1e-9:
        fail(label, "null ideal is not zero")


def check_energy(row: dict) -> None:
    from znepro import MitigationResult

    label = row["label"]
    terms = row.get("joint_terms")
    hamiltonian = row.get("hamiltonian")
    if not isinstance(terms, dict) or not hamiltonian:
        fail(label, "chemistry row is missing joint terms or a Hamiltonian")
    result = MitigationResult.from_document({"joint_terms": terms})
    energy = float(result.compute_weighted_energy([(float(coeff), str(pauli)) for coeff, pauli in hamiltonian]))
    if abs(energy - float(row["weighted_mitigated_energy"])) > 1e-9:
        fail(label, "weighted energy does not match compute_weighted_energy")


def published_channel(row: dict) -> bool:
    return bool(row.get("reproducible")) and row.get("noise_model") == PUBLISHED_CHANNEL


def shot_sigma(expectation: float, shots: int) -> float:
    """Standard error of a mean of ±1 outcomes at this shot count."""
    variance = max(0.0, 1.0 - float(expectation) * float(expectation))
    return math.sqrt(variance / int(shots))


def counts_sha256(counts: dict) -> str:
    encoded = json.dumps(counts, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def load_frozen(path: Path) -> tuple[dict[str, dict], dict[str, dict]]:
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("schema") != FROZEN_SCHEMA:
        fail("frozen", "canonical input schema does not match")
    records = document.get("records")
    if not isinstance(records, list):
        fail("frozen", "canonical records are missing")
    payload = json.dumps(records, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(payload).hexdigest()
    if digest != document.get("sha256"):
        fail("frozen", "canonical expectation hash does not match")
    counts_path = path.parent / str(document.get("counts_file") or "")
    by_counts: dict[str, dict] = {}
    if not counts_path.is_file():
        fail("frozen", "canonical raw counts file is missing")
    for line in counts_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        by_counts[str(item["label"])] = item["counts"]
    indexed: dict[str, dict] = {}
    for record in records:
        label = str(record["label"])
        if label in indexed:
            fail("frozen", f"duplicate canonical label {label}")
        indexed[label] = record
    return indexed, by_counts


def check_frozen(row: dict, record: dict, counts: dict) -> None:
    label = row["label"]
    for key in ("job_id", "simulator_oracle"):
        if record.get(key) != row.get(key):
            fail(label, f"frozen {key} does not match the receipt")
    if int(record["shots"]) != int(row["shots"]) or int(record["seed"]) != int(row["seed"]):
        fail(label, "frozen shots or seed do not match the receipt")
    if abs(float(record["ideal"]) - float(row["ideal"])) > 1e-12:
        fail(label, "frozen ideal does not match the receipt")
    if abs(float(record["raw_expectation"]) - float(row["raw_expectation"])) > 1e-12:
        fail(label, "frozen raw expectation does not match the receipt")
    if not isinstance(counts, dict):
        fail(label, "frozen raw counts are missing")
    if counts_sha256(counts) != record.get("counts_sha256"):
        fail(label, "frozen raw counts hash does not match")
    if sum(int(value) for value in counts.values()) != int(row["shots"]):
        fail(label, "frozen raw counts do not sum to the receipt shots")
    raw = z_expectation({str(key): int(value) for key, value in counts.items()}, row["observable"])
    if abs(raw - float(row["raw_expectation"])) > 1e-12:
        fail(label, f"frozen histogram expectation {raw} differs from {row['raw_expectation']}")


def check_resample(row: dict) -> None:
    if not published_channel(row):
        return
    print(f"resample {row['label']}", flush=True)
    qasm, observable = rebuild(row)
    if observable != row["observable"]:
        fail(row["label"], f"rebuilt observable {observable} differs from {row['observable']}")
    noise = scale_noise(NOISE[row["device_profile"]], float(row["noise_scale"]))
    oracle = row["simulator_oracle"]
    sample = stim_sample if oracle == "stim" else aer_sample
    ideal, counts = sample(qasm, observable, noise, int(row["shots"]), int(row["seed"]))
    if abs(ideal - float(row["ideal"])) > 1e-9:
        fail(row["label"], f"resampled ideal {ideal} differs from {row['ideal']}")
    published = float(row["raw_expectation"])
    raw = z_expectation(counts, observable)
    tolerance = 3.5 * shot_sigma(published, int(row["shots"]))
    delta = abs(raw - published)
    if delta > tolerance:
        fail(
            row["label"],
            f"resampled raw {raw} differs from {published} by {delta}, above 3.5 sigma ({tolerance})",
        )
    print(
        f"  PASS {row['label']} oracle={oracle} drawn_shots={sum(counts.values())} "
        f"draw_sha256={counts_sha256(counts)} delta={delta:.6g} tolerance={tolerance:.6g}",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify the engine 0.2.0 public receipts")
    parser.add_argument("--receipts", type=Path, default=DEFAULT_RECEIPTS)
    parser.add_argument(
        "--mode",
        choices=("frozen", "resample"),
        default="frozen",
        help="frozen re-reads stored histograms; resample draws fresh Aer or Stim shots within 3.5 sigma of the receipt raw expectation",
    )
    parser.add_argument("--arithmetic-only", action="store_true", help="Skip the frozen histogram re-read and the fresh Aer/Stim draw")
    args = parser.parse_args()
    rows = load_rows(args.receipts)
    if not rows:
        raise SystemExit("no receipts")
    seen = set()
    published = []
    for row in rows:
        if row["job_id"] in seen:
            fail(row["label"], "duplicate job id")
        seen.add(row["job_id"])
        check_arithmetic(row)
        if published_channel(row):
            published.append(row)
    if len(published) != 22:
        fail("published", f"expected 22 published-channel receipts, found {len(published)}")
    mode = "arithmetic" if args.arithmetic_only else args.mode
    if mode == "frozen":
        indexed, by_counts = load_frozen(FROZEN_EXPECTATIONS)
        if set(indexed) != {row["label"] for row in published}:
            fail("frozen", "canonical labels do not match the 22 published receipts")
        for row in published:
            check_frozen(row, indexed[row["label"]], by_counts[row["label"]])
            print(f"  PASS {row['label']}", flush=True)
    elif mode == "resample":
        for row in published:
            check_resample(row)
    if mode in {"frozen", "resample"}:
        print(f"published_channel 22/22 PASS mode={mode}")
    mitigated = [abs(float(row["mitigated_expectation"])) for row in rows]
    seconds = sorted(float(row["seconds"]) for row in rows)
    middle = len(seconds) // 2
    median = seconds[middle] if len(seconds) % 2 else (seconds[middle - 1] + seconds[middle]) / 2
    print(
        f"ok mode={mode} receipts={len(rows)} physicality_violations=0 "
        f"max_abs_mitigated={max(mitigated):.6f} median_seconds={median:.3f} "
        f"shot_overhead=1"
    )


if __name__ == "__main__":
    sys.exit(main())
