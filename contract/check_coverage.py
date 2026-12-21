"""Run provider datasets with Open Contract's native coverage workflow."""
from __future__ import annotations

import argparse
from pathlib import Path
import os
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
PLUGIN_ROOT = ROOT.parent / "plugin"
RCFILE = ROOT / ".coveragerc"
OPEN_CONTRACTS = Path(os.environ.get(
    "OPEN_CONTRACTS", "/open-contract/contract-runner/python/src"
))
PREDICATES = Path(os.environ.get(
    "PREDICATES", "/open-contract/bootstrap-contracts/predicates/python/src"
))


def _command(args: list[str], *, env: dict[str, str], capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=capture,
        check=False,
    )


def _coverage_threshold(value: str) -> float:
    try:
        threshold = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a number from 0 to 100") from exc
    if not 0 <= threshold <= 100:
        raise argparse.ArgumentTypeError("must be between 0 and 100")
    return threshold


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-file",
        type=Path,
        default=os.environ.get("COVERAGE_FILE") or None,
        help="coverage.py data file (default: temporary file under /tmp; env: COVERAGE_FILE)",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=os.environ.get("CONTRACT_COVERAGE_REPORT_DIR", "/tmp/plugin-contract-coverage-html"),
        help="HTML report directory (default: /tmp/plugin-contract-coverage-html; env: CONTRACT_COVERAGE_REPORT_DIR)",
    )
    parser.add_argument(
        "--fail-under",
        type=_coverage_threshold,
        default=os.environ.get("CONTRACT_COVERAGE_FAIL_UNDER", "100"),
        help="minimum combined dataset coverage percentage (default: 100; env: CONTRACT_COVERAGE_FAIL_UNDER)",
    )
    parser.add_argument("--html", action="store_true", help="write coverage.py's HTML report")
    args = parser.parse_args(argv)

    with tempfile.TemporaryDirectory(prefix="plugin-contract-coverage-") as temp_dir:
        data_file = (args.data_file or Path(temp_dir) / ".coverage").expanduser().resolve()
        report_dir = args.report_dir.expanduser().resolve()
        data_file.parent.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(
            str(path) for path in (ROOT, OPEN_CONTRACTS, PREDICATES, Path(env.get("PYTHONPATH", ".")))
        )
        env["COVERAGE_FILE"] = str(data_file)

        provider_status = 0
        for index, provider in enumerate(("codex", "claude")):
            command = [
                sys.executable, "-m", "open_contracts_runner", "run",
                str(ROOT / "datasets" / f"{provider}.json"),
                "--reader", "reader:read_dataset", "--executor", "cli:evaluate", "--quiet",
                "--coverage", "--coverage-file", str(data_file),
                "--coverage-source", str(PLUGIN_ROOT / "src"),
                "--coverage-source", str(PLUGIN_ROOT / "hooks"),
            ]
            if index:
                command.append("--coverage-append")
            # The runner prints a per-provider report before the final combined
            # report. Those partial percentages are misleading to callers that
            # consume this command's output as the coverage result, so show them
            # only when the provider run itself fails.
            result = _command(command, env=env, capture=True)
            if result.returncode:
                if result.stdout:
                    print(result.stdout, end="")
                if result.stderr:
                    print(result.stderr, end="", file=sys.stderr)
                if not provider_status:
                    provider_status = result.returncode

        coverage_result = _command(
            [
                sys.executable, "-m", "open_contracts_runner", "coverage-report",
                "--coverage-file", str(data_file),
                "--coverage-source", str(PLUGIN_ROOT / "src"),
                "--coverage-source", str(PLUGIN_ROOT / "hooks"),
                "--coverage-threshold", str(args.fail_under),
            ],
            env=env,
        )
        if args.html:
            html_result = _command(
                [
                    sys.executable, "-m", "coverage", "html",
                    "--rcfile", str(RCFILE), "--data-file", str(data_file),
                    "--directory", str(report_dir),
                ],
                env=env,
            )
            if html_result.returncode:
                return html_result.returncode
            print(f"HTML coverage report: {report_dir / 'index.html'}")
        if coverage_result.returncode:
            return coverage_result.returncode
        return provider_status


if __name__ == "__main__":
    raise SystemExit(main())
