import shutil
import ssl
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from bank.client import BankClient, save_history
from bank.database import BankDatabase, BankError, to_grosze
from bank.server import BankServer, server_tls


@pytest.fixture
def db():
    database = BankDatabase(":memory:")
    yield database
    database.close()


@pytest.fixture
def accounts(db):
    return db.create_account("Anna", "1234", 10_000), db.create_account("Jan", "4321", 0)


@pytest.fixture
def connect(db):
    server = BankServer(("127.0.0.1", 0), db)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    clients = []

    def new():
        clients.append(BankClient(port=server.server_address[1]))
        return clients[-1]

    yield new
    for client in clients:
        client.close()
    server.shutdown()
    server.server_close()


def test_transfer(connect, accounts, db):
    anna, jan = accounts
    client = connect()
    assert client.call("login", account=anna, pin="1234").success
    assert client.call("transfer", to=jan, amount="25,50").data["balance"] == 7_450
    assert db.balance(jan) == 2_550
    assert client.call("history").data["history"][0]["amount"] == -2_550


def test_operations_need_login(connect, accounts):
    client = connect()
    for action in ("balance", "withdraw", "transfer", "history"):
        assert not client.call(action, amount="1", to=accounts[1]).success


def test_client_cannot_choose_a_source_account(connect, accounts, db):
    anna, jan = accounts
    client = connect()
    client.call("login", account=jan, pin="4321")
    assert not client.call("transfer", from_account=anna, to=jan, amount="10").success
    assert db.balance(anna) == 10_000


def test_failed_transfer_changes_nothing(accounts, db):
    with pytest.raises(BankError):
        db.transfer(accounts[0], "0000", 500)
    assert db.balance(accounts[0]) == 10_000
    assert db.history(accounts[0]) == []


def test_account_is_locked_after_three_wrong_pins(accounts, db):
    for _ in range(3):
        with pytest.raises(BankError, match="Nieprawidłowy"):
            db.login(accounts[0], "9999")
    with pytest.raises(BankError, match="zablokowane"):
        db.login(accounts[0], "1234")


def test_parallel_withdrawals_never_go_below_zero(accounts, db):
    def withdraw(_):
        try:
            db.withdraw(accounts[0], 3_000)
            return 1
        except BankError:
            return 0

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(withdraw, range(20))) == 3
    assert db.balance(accounts[0]) == 1_000


@pytest.mark.parametrize("value", ["0", "-5", "abc", "1,999", "NaN", "Infinity", None, "1000001", "1e999999"])
def test_bad_amounts(value):
    with pytest.raises(BankError):
        to_grosze(value)


def test_bad_message(connect):
    client = connect()
    client._stream.write(b"to nie jest json\n")
    client._stream.flush()
    assert b"Nieprawid" in client._stream.readline()


def test_pin_is_not_stored_in_plain_text(accounts, db):
    row = db._db.execute("SELECT * FROM accounts").fetchone()
    assert "1234" not in [str(x) for x in row]


def test_change_pin(connect, accounts, db):
    client = connect()
    client.call("login", account=accounts[0], pin="1234")
    assert not client.call("change_pin", old="0000", new="5678").success
    assert not client.call("change_pin", old="1234", new="12").success
    assert client.call("change_pin", old="1234", new="5678").success
    assert db.login(accounts[0], "5678") == "Anna"
    with pytest.raises(BankError):
        db.login(accounts[0], "1234")


def test_history_file(tmp_path):
    path = tmp_path / "historia.csv"
    save_history(path, [{"date": "2026-01-01 10:00:00", "kind": "wypłata", "amount": -2550}])
    assert path.read_text(encoding="utf-8-sig").splitlines()[1] == "2026-01-01 10:00:00;wypłata;-25,50"


@pytest.mark.skipif(not shutil.which("openssl"), reason="brak programu openssl")
def test_tls(tmp_path, db, accounts):
    certificate, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost"]
        + ["-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"]
        + ["-addext", "keyUsage=critical,digitalSignature,keyCertSign"]
        + ["-keyout", str(key), "-out", str(certificate)],
        check=True,
        capture_output=True,
    )
    server = BankServer(("127.0.0.1", 0), db, server_tls(str(certificate), str(key)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        with pytest.raises(ssl.SSLError):
            ssl.create_default_context().wrap_socket(BankClient(port=port)._socket, server_hostname="127.0.0.1")
        client = BankClient(port=port, ca=str(certificate))
        assert client._socket.version() in ("TLSv1.2", "TLSv1.3")
        assert client.call("login", account=accounts[0], pin="1234").success
        client.close()
    finally:
        server.shutdown()
        server.server_close()
