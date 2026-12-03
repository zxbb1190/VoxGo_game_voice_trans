"""Keep exact patch build inputs under a versioned Git tag outside Release downloads."""
import argparse
from pathlib import Path
import re
import subprocess


INPUTS = (
    "lite-r0.inventory.json", "full-r0.inventory.json", "full-cuda-r0.inventory.json",
    "patch-python.txt", "patch-requirements.txt",
)


def git(*args, data=None):
    return subprocess.check_output(["git", *args], input=data)


def archive_tree(directory):
    entries = []
    for name in INPUTS:
        content = (directory / name).read_bytes()
        if not content:
            raise ValueError(f"Empty patch input: {name}")
        blob = git("hash-object", "-w", "--stdin", data=content).strip()
        entries.append(b"100644 blob " + blob + b"\t" + name.encode("ascii") + b"\n")
    return git("mktree", data=b"".join(entries)).decode("ascii").strip()


def fetch_commit(ref):
    git("fetch", "--no-tags", "origin", ref)
    return git("rev-parse", "--verify", "FETCH_HEAD^{commit}").decode("ascii").strip()


def store(ref, directory):
    tree = archive_tree(directory)
    if not git("ls-remote", "--refs", "origin", ref).strip():
        commit = git("-c", "user.name=VoxGo Release", "-c", "user.email=release@users.noreply.github.com",
                     "commit-tree", tree, "-m", f"Archive patch build inputs for {ref.rsplit('/', 1)[1]}")
        try:
            git("push", "origin", f"{commit.decode('ascii').strip()}:{ref}")
        except subprocess.CalledProcessError:
            # A concurrent identical publication is safe. Other failures stay visible.
            if not git("ls-remote", "--refs", "origin", ref).strip():
                raise
    commit = fetch_commit(ref)
    if git("rev-parse", f"{commit}^{{tree}}").decode("ascii").strip() != tree:
        raise ValueError(f"Published patch inputs differ for {ref}")


def restore(ref, directory):
    commit = fetch_commit(ref)
    contents = {name: git("show", f"{commit}:{name}") for name in INPUTS}
    directory.mkdir(parents=True, exist_ok=True)
    for name, data in contents.items():
        (directory / name).write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("store", "restore"))
    parser.add_argument("--version", required=True)
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", args.version):
        parser.error("Expected a MAJOR.MINOR.PATCH base version")
    ref = f"refs/tags/patch-base-v{args.version}"
    if args.action == "store":
        store(ref, args.directory)
    else:
        restore(ref, args.directory)
