#!/usr/bin/env python3
"""Manage local PAH_Shared installations without network access.

`link` uses a managed .pth file and needs no pip. `wheel` builds a versioned
wheel and force-reinstalls it in discovered virtual environments. The script
never creates/replaces an application's virtual environment.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from typing import NamedTuple

SHARED_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = SHARED_ROOT / "src"
CONSUMERS = (
    "Project_Assistant_Host",
    "pyPIQUE",
    "HSQA_DBN",
    "ML_Lab",
    "Code_Repository_Cataloguer",
)
PTH_NAME = "00_pah_shared_local_dev.pth"
PTH_MARKER = "# PAH_Shared managed local development source link v1"


class Consumer(NamedTuple):
    name: str
    python: Path
    site_packages: Path


def python_in(repo: Path, venv_name: str) -> Path:
    return repo / venv_name / "bin" / "python"


def probe_consumer(repo: Path, venv_name: str) -> Consumer | None:
    python = python_in(repo, venv_name)
    if not python.exists():
        print(f"SKIP {repo.name}: no {venv_name}/bin/python", flush=True)
        return None
    probe = (
        "import json,sys,sysconfig;"
        "print(json.dumps({'prefix':sys.prefix,'base':sys.base_prefix,"
        "'purelib':sysconfig.get_path('purelib')}))"
    )
    result = subprocess.run([str(python), "-c", probe], capture_output=True, text=True)
    if result.returncode:
        print(f"ERROR {repo.name}: cannot query interpreter: {result.stderr.strip()}", flush=True)
        return None
    try:
        data = json.loads(result.stdout)
        if Path(data["prefix"]).resolve() == Path(data["base"]).resolve():
            print(f"ERROR {repo.name}: interpreter is not an isolated virtual environment", flush=True)
            return None
        expected = (repo / venv_name).resolve()
        if Path(data["prefix"]).resolve() != expected:
            print(f"ERROR {repo.name}: interpreter prefix does not match {expected}", flush=True)
            return None
        site_packages = Path(data["purelib"]).resolve()
        if not site_packages.is_relative_to(expected):
            print(f"ERROR {repo.name}: site-packages is outside virtual environment", flush=True)
            return None
    except (KeyError, ValueError, TypeError, OSError) as error:
        print(f"ERROR {repo.name}: invalid virtual environment metadata ({error})", flush=True)
        return None
    return Consumer(repo.name, python, site_packages)


def link_text() -> str:
    # A normal path-only .pth does not override an already installed old wheel.
    # Priority is deliberate in development mode; unlink restores wheel imports.
    return f"{PTH_MARKER}\nimport sys; sys.path.insert(0, {str(SOURCE_ROOT.resolve())!r})\n"


def linked_file(consumer: Consumer) -> Path:
    return consumer.site_packages / PTH_NAME


def link(consumer: Consumer) -> bool:
    dest = linked_file(consumer)
    if dest.exists() and not dest.read_text(encoding="utf-8").startswith(PTH_MARKER):
        print(f"ERROR {consumer.name}: unmanaged file already at {dest}")
        return False
    old_text = dest.read_text(encoding="utf-8") if dest.exists() else None
    dest.write_text(link_text(), encoding="utf-8")
    result = subprocess.run(
        [str(consumer.python), "-c", "import pah_shared; print(pah_shared.__file__)"],
        capture_output=True, text=True,
    )
    expected = (SOURCE_ROOT / "pah_shared" / "__init__.py").resolve()
    if result.returncode or Path(result.stdout.strip()).resolve() != expected:
        if old_text is None:
            dest.unlink()
        else:
            dest.write_text(old_text, encoding="utf-8")
        print(f"ERROR {consumer.name}: link verification failed: {result.stderr.strip() or result.stdout.strip()}")
        return False
    print(f"LINK {consumer.name}: {expected}")
    return True


def unlink(consumer: Consumer) -> bool:
    dest = linked_file(consumer)
    if not dest.exists():
        print(f"OK {consumer.name}: no development link")
        return True
    if not dest.read_text(encoding="utf-8").startswith(PTH_MARKER):
        print(f"ERROR {consumer.name}: refusing to remove unmanaged {dest}")
        return False
    dest.unlink()
    print(f"UNLINK {consumer.name}")
    return True


def status(consumer: Consumer) -> bool:
    linked = linked_file(consumer).exists()
    result = subprocess.run(
        [str(consumer.python), "-c", "import pah_shared; print(pah_shared.__version__); print(pah_shared.__file__)"],
        capture_output=True, text=True,
    )
    if result.returncode:
        print(f"{consumer.name}: {'LINKED' if linked else 'UNLINKED'}, unavailable ({result.stderr.strip()})")
        return False
    version, origin = result.stdout.strip().splitlines()[-2:]
    print(f"{consumer.name}: {'LINKED' if linked else 'WHEEL'}, {version}, {origin}")
    return True


def build_wheel(output_dir: Path) -> Path | None:
    output_dir.mkdir(parents=True, exist_ok=True)
    # Select this package version specifically, without deleting older wheels.
    pyproject = (SHARED_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([0-9][^"\s]*)"\s*$', pyproject, re.MULTILINE)
    if match is None:
        print("ERROR: unable to read package version from pyproject.toml")
        return None
    version = match.group(1)
    cmd = [sys.executable, "-m", "pip", "wheel", "--no-index", "--no-deps",
           "--no-build-isolation", "--no-cache-dir", "--wheel-dir", str(output_dir),
           str(SHARED_ROOT)]
    env = os.environ.copy()
    env.update(PIP_NO_INDEX="1", PIP_DISABLE_PIP_VERSION_CHECK="1")
    print("BUILD", " ".join(cmd), flush=True)
    result = subprocess.run(cmd, env=env)
    wheels = sorted(output_dir.glob(f"pah_shared-{version}-*.whl"))
    if result.returncode or len(wheels) != 1:
        print("ERROR: offline build tools unavailable or build failed. Use `link` meanwhile; "
              "wheel builds require pip, setuptools and wheel/build tooling in the builder interpreter.")
        return None
    print(f"BUILT {wheels[0]}")
    return wheels[0]


def install_wheel(consumer: Consumer, wheel: Path) -> bool:
    check = subprocess.run([str(consumer.python), "-m", "pip", "--version"],
                           capture_output=True, text=True)
    if check.returncode:
        bootstrap = subprocess.run([str(consumer.python), "-m", "ensurepip", "--upgrade"],
                                   capture_output=True, text=True)
        if bootstrap.returncode:
            print(f"ERROR {consumer.name}: pip missing and ensurepip unavailable; "
                  "use `link` (requires no pip).")
            return False
    cmd = [str(consumer.python), "-m", "pip", "install", "--no-index", "--no-deps",
           "--no-cache-dir", "--force-reinstall", str(wheel)]
    env = os.environ.copy()
    env.update(PIP_NO_INDEX="1", PIP_DISABLE_PIP_VERSION_CHECK="1")
    result = subprocess.run(cmd, env=env)
    if result.returncode:
        print(f"ERROR {consumer.name}: wheel install failed; existing dev link (if any) remains")
        return False
    if not unlink(consumer):
        return False
    return status(consumer)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("link", "unlink", "status", "build", "wheel"))
    parser.add_argument("--repos-root", type=Path, default=Path.home() / "Documents" / "repos")
    parser.add_argument("--venv-name", default=".venv")
    parser.add_argument("--consumer", action="append", choices=CONSUMERS,
                        help="Repeat to select a subset; default is all five")
    parser.add_argument("--wheel", type=Path, help="Existing local wheel for `wheel` action")
    parser.add_argument("--output-dir", type=Path, default=SHARED_ROOT / "dist")
    args = parser.parse_args(argv)
    if args.action == "build":
        return 0 if build_wheel(args.output_dir.resolve()) else 1
    if args.wheel and args.action != "wheel":
        parser.error("--wheel requires the wheel action")
    selected = tuple(dict.fromkeys(args.consumer or CONSUMERS))
    consumers = []
    for name in selected:
        c = probe_consumer(args.repos_root.expanduser() / name, args.venv_name)
        if c is not None:
            consumers.append(c)
    if not consumers:
        print("ERROR: no usable consumer virtual environments found")
        return 1
    if args.action == "wheel":
        if args.wheel:
            wheel = args.wheel.expanduser().resolve()
            if not wheel.is_file() or not wheel.name.startswith("pah_shared-") or wheel.suffix != ".whl":
                parser.error("--wheel must be an existing pah_shared-*.whl file")
        else:
            wheel = build_wheel(args.output_dir.resolve())
            if wheel is None:
                return 1
        fn = lambda c: install_wheel(c, wheel)
    else:
        fn = {"link": link, "unlink": unlink, "status": status}[args.action]
    results = [fn(consumer) for consumer in consumers]
    print(f"Summary: {sum(results)}/{len(results)} environments successful")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
