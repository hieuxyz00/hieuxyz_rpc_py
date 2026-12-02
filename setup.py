"""Package metadata lives in pyproject.toml; wheel builds enforce static typing."""

import subprocess
import sys
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py


class CheckedBuild(build_py):
    """Reject type errors before copying source into a wheel."""

    def run(self):
        root = Path(__file__).resolve().parent
        subprocess.run(
            [
                sys.executable,
                "-m",
                "mypy",
                "--config-file",
                str(root / "pyproject.toml"),
                str(root / "src"),
            ],
            cwd=root,
            check=True,
        )
        super().run()


setup(cmdclass={"build_py": CheckedBuild})
