import re
import shutil
import subprocess
import sys
import venv
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the daily job is a Windows batch file")

BAT = Path(__file__).resolve().parents[1] / "ingest_daily.bat"
STEPS = {
    "livetennis": ["--days-back", "1", "--days-ahead", "1"],
    "prizepicks": [],
    "odds_api": [],
    "elo": ["--web"],
    "player_stats": ["--today-only", "--match-days-back", "0", "--match-days-ahead", "1", "--skip-computed-today"],
}


@pytest.fixture(scope="module")
def sandbox(tmp_path_factory):
    """The real batch file beside stub ingest modules, so no step reaches a network or database."""
    root = tmp_path_factory.mktemp("daily job")
    shutil.copy(BAT, root / BAT.name)
    venv.create(root / ".venv", with_pip=False)
    (root / "logs").mkdir()
    (root / "app" / "ingest").mkdir(parents=True)
    return root


def run_job(root, exit_codes):
    log = root / "logs" / "ingest_daily.log"
    log.unlink(missing_ok=True)
    for step in STEPS:
        (root / "app" / "ingest" / f"{step}.py").write_text(
            f"import sys\nprint('ran {step}', sys.argv[1:])\nsys.exit({exit_codes.get(step, 0)})\n", encoding="utf-8")
    code = subprocess.run(["cmd.exe", "/c", str(root / BAT.name)], timeout=60).returncode
    return code, log.read_text(encoding="utf-8")


def test_a_clean_run_exits_zero_and_runs_every_step_with_its_arguments(sandbox):
    code, log = run_job(sandbox, {})
    assert code == 0
    assert re.findall(r"ran (\w+) (\[.*\])", log) == [(step, str(args)) for step, args in STEPS.items()]
    assert "FAILED" not in log and "Done" in log


@pytest.mark.parametrize("failures", [{"elo": 1}, {"livetennis": 1, "prizepicks": 75}, {"player_stats": 1}],
                         ids=["one", "several", "last"])
def test_failed_steps_are_named_and_fail_the_job_without_stopping_later_steps(sandbox, failures):
    code, log = run_job(sandbox, failures)
    assert code == 1
    assert re.findall(r"ran (\w+)", log) == list(STEPS)
    assert re.findall(r"STEP FAILED (\w+) exit (\d+)", log) == [(s, str(c)) for s, c in failures.items()]
    assert f"Done with FAILED steps: {' '.join(failures)}" in log
