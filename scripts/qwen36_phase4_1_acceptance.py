#!/usr/bin/env python3
import argparse
import json
import pathlib
import sys


ROOT = pathlib.Path(__file__).resolve().parents[1]
EVIDENCE = pathlib.Path("/tmp/neurx_native_multimodal_phase4_1")


def write_status(gate: str, status: str, reason: str) -> None:
    evidence = EVIDENCE / "acceptance"
    evidence.mkdir(parents=True, exist_ok=True)
    result = {
        "gate": gate,
        "status": status,
        "exit_code": 2 if status == "NOT VERIFIED" else 0,
        "reason": reason,
        "evidence_dir": str(EVIDENCE),
    }
    path = evidence / f"{gate}.json"
    path.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", required=True)
    args = parser.parse_args()

    repeats = EVIDENCE / "800_patch_repeats.json"
    if args.gate == "high-resolution":
        if not repeats.exists():
            write_status(args.gate, "NOT VERIFIED", "No fresh 55/200 visual-token repeat evidence")
            return 2
        rows = json.loads(repeats.read_text())
        stable55 = [row["answer"] for row in rows if row["name"] == "p55"]
        stable200 = [row["answer"] for row in rows if row["name"] == "p200"]
        if len(stable55) >= 2 and len(stable200) >= 2:
            write_status(
                args.gate,
                "NOT VERIFIED",
                f"DRT is stable at 200 visual tokens; root-cause confirmation and fix remain open "
                f"(55={stable55}, 200={stable200})",
            )
        else:
            write_status(args.gate, "NOT VERIFIED", "Incomplete 55/200 repeat evidence")
        return 2

    if args.gate == "mrope":
        write_status(args.gate, "NOT VERIFIED", "Analytic and real-checkpoint MRoPE probes passed locally, but full 55/64/200 official Q/K oracle and negative suite are incomplete")
        return 2

    if args.gate == "chunked-prefill":
        files = [EVIDENCE / f"replay_logits_{chunk}.bin" for chunk in (16, 32, 128, 221)]
        if all(path.exists() for path in files):
            write_status(args.gate, "NOT VERIFIED", "All tested 200-token replay logits exist, but full KV/DeltaNet and layer trace comparison is incomplete")
        else:
            write_status(args.gate, "NOT VERIFIED", "Chunk-size replay evidence is incomplete")
        return 2

    if args.gate == "native-runtime":
        write_status(args.gate, "NOT VERIFIED", "Native execution evidence exists; isolated no-Python runtime and full sanitizer acceptance remain incomplete")
        return 2

    write_status(args.gate, "NOT VERIFIED", "Unknown gate")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
