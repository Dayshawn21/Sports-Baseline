"""The hosted API installs requirements-api.txt, which leaves out scikit-learn.

LightGBM imports scikit-learn whenever it is installed, about 49 MB of the
512 MB instance, and nothing on the request path uses it. These tests keep it
that way: a request-path import fails here instead of on the next deploy.
"""
import ast
import re
import subprocess
import sys
from importlib.metadata import packages_distributions
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]


def _packages(path: Path) -> set[str]:
    names: set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith(("#", "-r")):
            names.add(re.split(r"[\[=<>~!]", line, maxsplit=1)[0].lower())
    return names


def test_the_hosted_install_leaves_out_scikit_learn_and_dev_tools():
    hosted = _packages(API_DIR / "requirements-api.txt")

    assert "scikit-learn" not in hosted
    assert "pytest" not in hosted
    assert "ruff" not in hosted
    assert {"fastapi", "lightgbm", "joblib", "pandas", "sentry-sdk"} <= hosted


def test_the_full_install_is_the_hosted_one_plus_the_extras():
    text = (API_DIR / "requirements.txt").read_text(encoding="utf-8")

    assert "-r requirements-api.txt" in text.splitlines()
    assert _packages(API_DIR / "requirements.txt") == {"scikit-learn", "pytest", "ruff"}


def test_the_app_starts_without_scikit_learn():
    code = "import sys; sys.modules['sklearn'] = None; import app.main"

    result = subprocess.run(
        [sys.executable, "-c", code], cwd=API_DIR, capture_output=True, text=True, timeout=120,
    )

    assert result.returncode == 0, result.stderr[-2000:]


def test_the_app_and_its_models_load_without_lightgbm():
    code = (
        "import sys; sys.modules['lightgbm'] = sys.modules['joblib'] = None; import app.main; "
        "from app.ml.registry import ModelRegistry; "
        "assert ModelRegistry(app.main.MODELS_DIR).get_ml_version('ATP') == 'logit-v1'"
    )

    result = subprocess.run(
        [sys.executable, "-c", code], cwd=API_DIR, capture_output=True, text=True, timeout=120,
    )

    assert result.returncode == 0, result.stderr[-2000:]


def _module_file(name: str) -> Path | None:
    base = API_DIR.joinpath(*name.split("."))
    return next((f for f in (base.with_suffix(".py"), base / "__init__.py") if f.is_file()), None)


def _imports(path: Path) -> set[str]:
    """Every absolute name a file imports, including inside functions, which run on a request."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path} uses a relative import, which this walk does not follow"
            names |= {str(node.module)} | {f"{node.module}.{alias.name}" for alias in node.names}
    return names


def _third_party_imports() -> dict[str, str]:
    """Each outside package the API can import, with one app module that imports it."""
    found: dict[str, str] = {}
    seen: set[str] = set()
    queue = ["app.main"]
    while queue:
        module = queue.pop()
        path = _module_file(module)
        if module in seen or path is None:
            continue
        seen.add(module)
        for name in _imports(path):
            top = name.split(".")[0]
            if top == "app":
                queue.append(name)
            elif top not in sys.stdlib_module_names:
                found.setdefault(top, module)
    assert len(seen) > 100, "the walk from app.main stopped early"
    return found


def test_every_package_the_api_imports_is_listed_for_the_hosted_install():
    """SciPy once reached Render only because LightGBM depends on it."""
    hosted = {re.sub(r"[-_.]+", "-", name) for name in _packages(API_DIR / "requirements-api.txt")}
    owners = packages_distributions()

    undeclared = {
        package: module for package, module in _third_party_imports().items()
        if not {re.sub(r"[-_.]+", "-", d).lower() for d in owners.get(package, [package])} & hosted
    }

    assert undeclared == {}
