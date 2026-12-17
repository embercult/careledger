import hashlib
import threading

from careledger.blobs import store


def test_store_is_content_addressed_and_idempotent(tmp_path):
    data = b"report bytes"
    ref = store(tmp_path, data)
    assert ref == f"blobs/{hashlib.sha256(data).hexdigest()[:2]}/{hashlib.sha256(data).hexdigest()}"
    assert store(tmp_path, data) == ref and (tmp_path / ref).read_bytes() == data


def test_concurrent_store_of_same_bytes_never_fails(tmp_path):
    """Windows refuses os.replace onto a file another thread just placed; both callers must still succeed."""
    for round_ in range(20):
        data = f"same bytes {round_}".encode() * 50_000
        barrier, errors, refs = threading.Barrier(8), [], []

        def go():
            barrier.wait()
            try:
                refs.append(store(tmp_path, data))
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=go) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        assert errors == [], errors[:1]
        assert len(set(refs)) == 1 and (tmp_path / refs[0]).read_bytes() == data
    assert not [p for p in tmp_path.rglob(".tmp-*")], "temp files left behind"
