from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import threading
from decimal import Decimal

MAX_AMOUNT = 100_000_000
MAX_ATTEMPTS = 3


class BankError(Exception):
    pass


def to_grosze(value: object) -> int:
    try:
        amount = Decimal(str(value).strip().replace(",", ".")) * 100
    except ArithmeticError:
        raise BankError("Nieprawidłowa kwota") from None
    if not amount.is_finite() or amount != amount.to_integral_value():
        raise BankError("Nieprawidłowa kwota")
    if not 0 < amount <= MAX_AMOUNT:
        raise BankError("Kwota musi być większa od 0 i nie większa niż 1 000 000 zł")
    return int(amount)


def format_pln(grosze: int) -> str:
    return f"{grosze // 100},{grosze % 100:02d} PLN"


def _hash_pin(pin: str, salt: bytes) -> bytes:
    return hashlib.scrypt(pin.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)


class BankDatabase:
    def __init__(self, path: str = "bank.db"):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        with self._db:
            self._db.execute(
                """CREATE TABLE IF NOT EXISTS accounts (
                    number TEXT PRIMARY KEY, owner TEXT NOT NULL, salt BLOB NOT NULL, pin BLOB NOT NULL,
                    balance INTEGER NOT NULL CHECK (balance >= 0), attempts INTEGER NOT NULL DEFAULT 0)"""
            )
            self._db.execute(
                """CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY, account TEXT NOT NULL REFERENCES accounts(number), kind TEXT NOT NULL,
                    amount INTEGER NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"""
            )

    def close(self) -> None:
        self._db.close()

    @staticmethod
    def _check_pin(pin: str) -> None:
        if not (pin.isascii() and pin.isdigit() and 4 <= len(pin) <= 8):
            raise BankError("PIN musi mieć od 4 do 8 cyfr")

    def create_account(self, owner: str, pin: str, balance: int = 0) -> str:
        if not owner.strip():
            raise BankError("Podaj właściciela konta")
        self._check_pin(pin)
        salt = secrets.token_bytes(16)
        number = "".join(secrets.choice("0123456789") for _ in range(16))
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO accounts (number, owner, salt, pin, balance) VALUES (?, ?, ?, ?, ?)",
                (number, owner.strip(), salt, _hash_pin(pin, salt), balance),
            )
        return number

    def login(self, number: str, pin: str) -> str:
        with self._lock:
            row = self._db.execute(
                "SELECT owner, salt, pin, attempts FROM accounts WHERE number = ?", (number,)
            ).fetchone()
            owner, salt, stored, attempts = row or ("", b"0" * 16, b"", 0)
            valid = hmac.compare_digest(_hash_pin(pin, salt), stored)
            if row and attempts >= MAX_ATTEMPTS:
                raise BankError("Konto jest zablokowane po 3 błędnych próbach")
            if row:
                with self._db:
                    self._db.execute(
                        "UPDATE accounts SET attempts = ? WHERE number = ?", (0 if valid else attempts + 1, number)
                    )
            if not valid:
                raise BankError("Nieprawidłowy numer konta lub PIN")
            return owner

    def change_pin(self, number: str, old: str, new: str) -> None:
        self._check_pin(new)
        if new == old:
            raise BankError("Nowy PIN musi być inny niż obecny")
        self.login(number, old)
        salt = secrets.token_bytes(16)
        with self._lock, self._db:
            self._db.execute(
                "UPDATE accounts SET salt = ?, pin = ? WHERE number = ?", (salt, _hash_pin(new, salt), number)
            )

    def balance(self, number: str) -> int:
        with self._lock:
            return self._db.execute("SELECT balance FROM accounts WHERE number = ?", (number,)).fetchone()[0]

    def _change(self, number: str, amount: int, kind: str) -> None:
        cursor = self._db.execute(
            "UPDATE accounts SET balance = balance + ? WHERE number = ? AND balance + ? >= 0", (amount, number, amount)
        )
        if cursor.rowcount != 1:
            raise BankError("Brak wystarczających środków" if amount < 0 else "Konto docelowe nie istnieje")
        self._db.execute("INSERT INTO history (account, kind, amount) VALUES (?, ?, ?)", (number, kind, amount))

    def deposit(self, number: str, amount: int) -> None:
        with self._lock, self._db:
            self._change(number, amount, "wpłata")

    def withdraw(self, number: str, amount: int) -> None:
        with self._lock, self._db:
            self._change(number, -amount, "wypłata")

    def transfer(self, source: str, target: str, amount: int) -> None:
        if source == target:
            raise BankError("Nie można zrobić przelewu na to samo konto")
        with self._lock, self._db:
            self._change(source, -amount, "przelew wychodzący")
            self._change(target, amount, "przelew przychodzący")

    def history(self, number: str, limit: int = 10) -> list[tuple[str, str, int]]:
        with self._lock:
            return self._db.execute(
                "SELECT created, kind, amount FROM history WHERE account = ? ORDER BY id DESC LIMIT ?", (number, limit)
            ).fetchall()
