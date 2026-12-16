# -*- coding: utf-8 -*-
"""crypto_box key source: env key vs. an existing data.key next to the DB (deploy migration safety)."""
import base64
import os

import pytest

from server.crypto_box import CryptoBox


def _b64(b):
    return base64.b64encode(b).decode()


def test_file_key_created_and_reused_without_env(tmp_path, monkeypatch):
    monkeypatch.delenv("LIFEGUARD_DATA_KEY", raising=False)
    db = str(tmp_path / "lg.db")
    c1 = CryptoBox.for_db(db)
    token = c1.encrypt("secret")
    assert os.path.exists(tmp_path / "data.key")
    assert CryptoBox.for_db(db).decrypt(token) == "secret"


def test_env_key_equal_to_existing_file_key_is_accepted(tmp_path, monkeypatch):
    monkeypatch.delenv("LIFEGUARD_DATA_KEY", raising=False)
    db = str(tmp_path / "lg.db")
    token = CryptoBox.for_db(db).encrypt("secret")
    monkeypatch.setenv("LIFEGUARD_DATA_KEY", (tmp_path / "data.key").read_text().strip())
    assert CryptoBox.for_db(db).decrypt(token) == "secret"


def test_env_key_different_from_existing_file_key_refuses_to_start(tmp_path, monkeypatch):
    monkeypatch.delenv("LIFEGUARD_DATA_KEY", raising=False)
    db = str(tmp_path / "lg.db")
    CryptoBox.for_db(db)
    monkeypatch.setenv("LIFEGUARD_DATA_KEY", _b64(os.urandom(32)))
    with pytest.raises(RuntimeError, match="data.key"):
        CryptoBox.for_db(db)


def test_env_key_without_file_writes_no_file(tmp_path, monkeypatch):
    monkeypatch.setenv("LIFEGUARD_DATA_KEY", _b64(os.urandom(32)))
    CryptoBox.for_db(str(tmp_path / "lg.db"))
    assert not os.path.exists(tmp_path / "data.key")
