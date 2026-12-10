"""Check and reproduce the exact public V53 reference with explicit local inputs."""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys

from algorithms.cost_model import overall_score
from algorithms.submission import TASKS, fingerprint, pilot_manifest


NOTEBOOK = (
    "https://www.kaggle.com/code/goodpjw2008/qcc-shorter-chemistry-loaders-lb-33-62285"
    "?scriptVersionId=377338471"
)
AUTHOR_RECEIPT_SHA256 = "4f77fb8b485f7ab82855fc1ac677fd61a926dfe639697a5f68e0c6aca705390c"
SHOTS = {"invsqrt": 200_540_928, "dqi": 102_400, "dfthcsos": 78_016}
MEMBERS = {
    "invsqrt": {"invsqrt.kmb"},
    "dqi": {"dqi.kmb"},
    "dfthcsos": {"dfthcsos/submission.npz", *(f"dfthcsos/angle_k_{i}.kmb" for i in range(15))},
}
SCRIPTS = {
    "invsqrt": "invsqrt/verify_submission_invsqrt.py",
    "dfthcsos": "dfthcsos/verify.py",
}


def _cost(report: dict) -> float:
    try:
        cost = float(report.get("score"))
    except (TypeError, ValueError) as error:
        raise ValueError("Verifier report needs a numeric cost") from error
    if not math.isfinite(cost) or cost <= 0:
        raise ValueError("Verifier cost must be finite and positive")
    return cost


def check_reference(submission: Path, receipt: Path) -> dict:
    """Check the locally supplied author's receipt and all 18 reference members."""
    raw_receipt = receipt.read_bytes()
    digest = hashlib.sha256(raw_receipt).hexdigest()
    if digest != AUTHOR_RECEIPT_SHA256:
        raise ValueError("Author receipt SHA-256 differs from the V53 release")
    original = json.loads(raw_receipt)
    member_hashes = original["members"]
    if set(member_hashes) != set().union(*MEMBERS.values()):
        raise ValueError("Author receipt does not enumerate the 18 V53 members")

    for name, expected in member_hashes.items():
        if fingerprint(submission / name) != expected:
            raise ValueError(f"Public V53 SHA-256 mismatch: {name}")
    author_reports = original["verify"]
    costs = {task: _cost(author_reports[task]) for task in TASKS}
    local = overall_score(pilot_manifest()["local"]["reference_costs"], costs)
    if not math.isclose(local, original["gm"], rel_tol=1e-13):
        raise ValueError("Author receipt cost and geometric mean disagree")
    return {
        "status": "reference-hashes-matched",
        "study": "Public V53",
        "source_notebook": NOTEBOOK,
        "members": member_hashes,
        "member_count": len(member_hashes),
        "historical_author_receipt": {
            "sha256": digest,
            "local_total": original["gm"],
            "costs": costs,
            "verified_shots": {task: author_reports[task]["verified_shots"] for task in TASKS},
            "chemistry_family_sha256": author_reports["dfthcsos"]["submission_sha256"],
        },
        "author_kaggle_public_total": "33.62285",
    }


def _official_report(stdout: str) -> dict:
    # The official scripts can print progress before their final JSON object.
    lines = stdout.splitlines()
    for start, line in enumerate(lines):
        if line.startswith("{"):
            try:
                result = json.loads("\n".join(lines[start:]))
            except json.JSONDecodeError:
                continue
            if isinstance(result, dict) and "status" in result:
                return result
    raise ValueError("Official verifier produced no final JSON result")


def _verify_task(root: Path, task: str, submission: Path, max_workers: int | None) -> dict:
    script = root / SCRIPTS[task]
    if not script.is_file():
        raise FileNotFoundError(f"Missing official verifier: {script}")
    candidate = submission / ("invsqrt.kmb" if task == "invsqrt" else "dfthcsos")
    command = [sys.executable, "-B", str(script), str(candidate.resolve())]
    if task == "invsqrt" and max_workers is not None:
        command.extend(["--max-workers", str(max_workers)])
    search_path = [str(root), str(root.parent)]
    if os.environ.get("PYTHONPATH"):
        search_path.append(os.environ["PYTHONPATH"])
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(search_path))
    run = subprocess.run(command, cwd=root, env=env, stdout=subprocess.PIPE, text=True, check=False)
    if run.returncode and not run.stdout.strip():
        raise RuntimeError(f"{task}: official verifier exited with code {run.returncode} and no report")
    report = _official_report(run.stdout)
    if run.returncode or report["status"] != "PASS":
        raise ValueError(f"{task}: official verifier failed: {report.get('error', report['status'])}")
    return report


def verify_reference(data_root: Path, submission: Path, receipt: Path, task: str,
                     max_workers: int | None = None) -> dict:
    """Run the original Starter Kit entry points at their default salt and budgets."""
    if task not in ("all", *SCRIPTS):
        raise ValueError("Choose invsqrt, dfthcsos or all (both). DQI uses dqi-verify")
    if max_workers is not None and max_workers < 1:
        raise ValueError("--max-workers must be positive")
    reference = check_reference(submission, receipt)
    root = (data_root / "verifiers").resolve()
    requested = tuple(SCRIPTS) if task == "all" else (task,)
    results = {}
    for key in requested:
        result = _verify_task(root, key, submission, max_workers)
        _check_result(reference, key, result)
        results[key] = result
    return {
        "status": "public-reference-official-verifiers-passed",
        "salt": "",
        "results": results,
        "verifier_sha256": {key: fingerprint(root / SCRIPTS[key]) for key in requested},
        "files": {name: reference["members"][name] for key in requested for name in sorted(MEMBERS[key])},
    }


def _check_result(reference: dict, task: str, result: dict) -> None:
    if result.get("verified_shots") != SHOTS[task]:
        raise ValueError(f"{task}: report does not cover its full default budget")
    if task == "dfthcsos":
        digest = reference["historical_author_receipt"]["chemistry_family_sha256"]
        if result.get("submission_sha256") != digest:
            raise ValueError("dfthcsos: verifier family SHA-256 differs from the author receipt")
    elif result.get("circuit_sha256") != reference["members"][f"{task}.kmb"]:
        raise ValueError(f"{task}: verifier circuit SHA-256 differs from the author receipt")
    _cost(result)


def compare_results(reference: dict, reports: list[dict]) -> dict:
    """Compare compatible verification reports and combine costs only at full coverage."""
    results = {}
    for report in reports:
        if not isinstance(report, dict):
            raise ValueError("Expected a JSON object with task verification results")
        segmented = report.get("status") == "PASS_SEGMENTED"
        if segmented and "results" not in report:
            candidates = {"dqi": report}
        elif segmented or report.get("status") in (
            "public-reference-official-verifiers-passed", "local-task-verifiers-passed",
        ):
            candidates = report.get("results")
        else:
            raise ValueError("Expected a complete task verification report")
        if not isinstance(candidates, dict) or not candidates:
            raise ValueError("No verified tasks in report")
        for key, result in candidates.items():
            if key not in TASKS or key in results or (segmented and key != "dqi"):
                raise ValueError(f"Unexpected or duplicate task report: {key}")
            if not isinstance(result, dict):
                raise ValueError(f"{key}: malformed task report")
            salt = report.get("salt", result.get("salt"))
            if salt != "" or result.get("salt", "") != "":
                raise ValueError(f"{key}: report must record the official default salt")
            expected_status = "PASS_SEGMENTED" if result is report else "PASS"
            if result.get("status") != expected_status:
                raise ValueError(f"{key}: verifier did not pass")
            _check_result(reference, key, result)
            results[key] = {**result, "evidence": "segmented-replay" if segmented else "original-verifier"}

    author = reference["historical_author_receipt"]
    costs = {task: _cost(result) for task, result in results.items()}
    references = pilot_manifest()["local"]["reference_costs"]
    total = overall_score(references, costs) if set(costs) == set(TASKS) else None
    return {
        "status": "all-task-costs-compared" if total is not None else "partial-task-costs-compared",
        "task_results": {
            key: {
                "local_verifier_status": result["status"],
                "evidence": result["evidence"],
                "verified_shots": result["verified_shots"],
                "local_cost": costs[key],
                "author_receipt_cost": author["costs"][key],
                "matches_author_cost": math.isclose(costs[key], author["costs"][key], rel_tol=1e-12),
            }
            for key, result in results.items()
        },
        "local_total": total,
        "author_receipt_local_total": author["local_total"],
        "author_kaggle_public_total": reference["author_kaggle_public_total"],
    }
