"""Test artifacts stay inside the checkout, with inherited directory ACLs."""
import contextlib
import pathlib
import shutil
import uuid


@contextlib.contextmanager
def artifact_directory():
    root = pathlib.Path(__file__).resolve().parents[1]/'build'/'test-artifacts'
    root.mkdir(parents=True, exist_ok=True)
    path = root/uuid.uuid4().hex
    # tempfile's mode 0700 creates an inaccessible ACL in this Windows sandbox.
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path)
