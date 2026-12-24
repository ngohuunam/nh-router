from __future__ import annotations

import json

import pytest

from app.atoms.L0_foundation.backup_secret_transfer import (
    encode_secret_transfer,
    rekey_secret_transfer,
)
from app.atoms.L0_foundation.crypto_aead import decrypt_secret, encrypt_secret, generate_aead_key


def _rows(key: str) -> dict:
    return {
        "leg_credentials": [
            {"id": "api", "secret_ciphertext": encrypt_secret("sk-fake-api-key", key=key),
             "oauth_refresh_ciphertext": ""},
            {"id": "oauth", "secret_ciphertext": encrypt_secret("fake-access-token", key=key),
             "oauth_refresh_ciphertext": encrypt_secret("fake-refresh-token", key=key)},
        ],
        "clients": [{"id": "client", "token_ciphertext": encrypt_secret("fake-client-token", key=key)}],
    }


def test_encode_then_rekey_covers_all_values_without_mutating_rows() -> None:
    source_key = generate_aead_key()
    destination_key = generate_aead_key()
    rows = _rows(source_key)
    original = json.loads(json.dumps(rows))

    payload = encode_secret_transfer(rows, key=source_key)
    rekeyed = rekey_secret_transfer(rows, payload, key=destination_key)

    assert rows == original
    assert decrypt_secret(rekeyed["leg_credentials"][0]["secret_ciphertext"], key=destination_key) == "sk-fake-api-key"
    assert decrypt_secret(rekeyed["leg_credentials"][1]["secret_ciphertext"], key=destination_key) == "fake-access-token"
    assert decrypt_secret(rekeyed["leg_credentials"][1]["oauth_refresh_ciphertext"], key=destination_key) == "fake-refresh-token"
    assert decrypt_secret(rekeyed["clients"][0]["token_ciphertext"], key=destination_key) == "fake-client-token"
    with pytest.raises(ValueError):
        decrypt_secret(rekeyed["clients"][0]["token_ciphertext"], key=source_key)


@pytest.mark.parametrize("mutation", ["duplicate", "missing", "extra", "wrong_type"])
def test_rekey_rejects_incomplete_or_malformed_secret_mapping(mutation: str) -> None:
    key = generate_aead_key()
    rows = _rows(key)
    transfer = json.loads(encode_secret_transfer(rows, key=key))
    if mutation == "duplicate":
        transfer["entries"].append(dict(transfer["entries"][0]))
    elif mutation == "missing":
        transfer["entries"].pop()
    elif mutation == "extra":
        transfer["entries"].append({"table": "clients", "id": "ghost", "column": "token_ciphertext", "value": "secret"})
    else:
        transfer["entries"][0]["value"] = 42

    with pytest.raises(ValueError) as error:
        rekey_secret_transfer(rows, json.dumps(transfer).encode(), key=generate_aead_key())
    assert "sk-fake-api-key" not in str(error.value)
    assert "fake-client-token" not in str(error.value)


def test_rekey_rejects_duplicate_json_keys_and_invalid_shapes() -> None:
    key = generate_aead_key()
    rows = _rows(key)
    for payload in (
        b'{"version":1,"version":1,"entries":[]}',
        b'{"version":1,"entries":[{"table":"clients","id":"x","id":"y","column":"token_ciphertext","value":"x"}]}',
        b'{"version":2,"entries":[]}',
    ):
        with pytest.raises(ValueError):
            rekey_secret_transfer(rows, payload, key=generate_aead_key())
