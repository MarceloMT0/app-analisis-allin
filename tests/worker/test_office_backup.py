import importlib.util
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

spec = importlib.util.spec_from_file_location("office_data", Path("scripts/office/office_data.py"))
office = importlib.util.module_from_spec(spec)
spec.loader.exec_module(office)


def test_streaming_backup_recovers_and_rejects_truncation_and_tampering(tmp_path):
    source = tmp_path / "data"
    source.write_bytes(b"private-example" * 200_000)
    key = AESGCM.generate_key(bit_length=256)
    sealed, recovered = tmp_path / "sealed", tmp_path / "recovered"
    office.encrypt(source, sealed, key)
    office.decrypt(sealed, recovered, key)
    assert office.digest(recovered) == office.digest(source)
    assert b"private-example" not in sealed.read_bytes()
    altered = tmp_path / "altered"
    data = bytearray(sealed.read_bytes())
    data[100] ^= 1
    altered.write_bytes(data)
    with pytest.raises(InvalidTag):
        office.decrypt(altered, tmp_path / "bad", key)
    altered.write_bytes(sealed.read_bytes()[:-20])
    with pytest.raises(ValueError, match="truncado"):
        office.decrypt(altered, tmp_path / "truncated", key)


def test_machine_protected_key_roundtrip():
    key = AESGCM.generate_key(bit_length=256)
    protected = office.protect(key)
    assert protected != key
    assert office.protect(protected, decrypt=True) == key
