import logging
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger("app")

GITHUB_URL = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]{1,39})/([A-Za-z0-9_.-]{1,100}?)(?:\.git)?/?$"
)
CLONE_TIMEOUT_SECONDS = 120
MAX_REPO_MB = 100
MAX_CHUNKS = 3000
MAX_REPOS_PER_USER = 5


class IndexingError(Exception):
    """A problem we can explain to the user in one sentence."""


def parse_github_url(url: str) -> tuple[str, str] | None:
    match = GITHUB_URL.match(url.strip())
    if not match:
        return None
    owner, name = match.groups()
    if owner.startswith(".") or name.startswith("."):
        return None
    return owner, name


def _make_writable(func, path, _exc):
    # Windows marks git's files read-only, which blocks deleting the folder
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _remove_tree(path: Path) -> None:
    # Python 3.12 renamed the rmtree error hook from onerror to onexc
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_make_writable)
    else:
        shutil.rmtree(path, onerror=_make_writable)


@contextmanager
def cloned_repo(owner: str, name: str) -> Iterator[tuple[Path, str]]:
    """Shallow-clone a public GitHub repo into a temp folder. Yields (folder, commit sha)."""
    tmp = Path(tempfile.mkdtemp(prefix="codebase-qa-"))
    dest = tmp / "repo"
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "https"}
    try:
        try:
            subprocess.run(
                [
                    "git", "-c", "core.symlinks=false", "clone",
                    "--depth", "1", "--single-branch", "--no-tags", "--",
                    f"https://github.com/{owner}/{name}.git", str(dest),
                ],
                env=env, capture_output=True, text=True, timeout=CLONE_TIMEOUT_SECONDS, check=True,
            )
        except subprocess.TimeoutExpired:
            raise IndexingError("Cloning took too long.")
        except subprocess.CalledProcessError as exc:
            logger.warning("git clone failed for %s/%s: %s", owner, name, (exc.stderr or "")[-300:])
            raise IndexingError("Could not clone the repository. Is it public?")

        sha = subprocess.run(
            ["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        size_mb = sum(
            p.stat().st_size
            for p in dest.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(dest).parts
        ) / 1_000_000
        if size_mb > MAX_REPO_MB:
            raise IndexingError(f"The repository is larger than {MAX_REPO_MB} MB.")
        yield dest, sha
    finally:
        try:
            _remove_tree(tmp)
        except OSError:
            logger.warning("could not delete temp folder %s", tmp)