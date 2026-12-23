import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"


def import_violations(module: str, source: str, *, package: bool = False) -> list[str]:
    tree = ast.parse(source)
    violations = []
    parts = module.split(".") if package else module.split(".")[:-1]
    feature = module.split(".")[1] if "." in module else ""
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        imports = []
        if isinstance(node, ast.Import):
            imports = [(alias.name, None) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            target = node.module or ""
            if node.level:
                target = ".".join(parts[:len(parts) - node.level + 1] + ([target] if target else []))
            imports = [(target, alias.name) for alias in node.names]
        for target, name in imports:
            if (target == "app.routers" or target.startswith("app.routers.")) and feature not in {"routers", "main"}:
                violations.append(f"{line}: domain imports HTTP transport {target}")
            if target.startswith("app.") and target.split(".")[1] != feature and (
                name and name.startswith("_") or any(part.startswith("_") for part in target.split(".")[2:])
            ):
                violations.append(f"{line}: cross-feature private import {target}.{name or ''}")
            if target == "app.db.metadata" and feature != "db":
                violations.append(f"{line}: feature imports eager application metadata")
    return violations


def test_production_imports_respect_feature_and_transport_boundaries():
    violations = []
    for path in sorted(APP.rglob("*.py")):
        module = "app." + ".".join(path.relative_to(APP).with_suffix("").parts)
        module = module.removesuffix(".__init__")
        violations.extend(f"{path.relative_to(APP)}:{message}" for message in import_violations(
            module, path.read_text(), package=path.name == "__init__.py",
        ))
    assert violations == []
