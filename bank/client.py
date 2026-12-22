from __future__ import annotations

import argparse
import csv
import getpass
import socket
import ssl
from pathlib import Path

from .database import format_pln
from .protocol import ProtocolError, Request, Response, receive, send


class BankClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 5555, ca: str | None = None):
        self._socket = socket.create_connection((host, port), timeout=10)
        if ca:
            try:
                self._socket = ssl.create_default_context(cafile=ca).wrap_socket(self._socket, server_hostname=host)
            except OSError:
                self._socket.close()
                raise
        self._stream = self._socket.makefile("rwb")

    def call(self, action: str, **data: str) -> Response:
        send(self._stream, Request(action, data))
        response = receive(self._stream, Response)
        if response is None:
            raise ConnectionError("Serwer zamknął połączenie")
        return response

    def close(self) -> None:
        self._stream.close()
        self._socket.close()


MENU = """
1. Zaloguj   2. Saldo     3. Przelew   4. Wypłata
5. Wpłata    6. Historia  7. Wyloguj   8. Zmień PIN
9. Zapisz historię do CSV              0. Wyjdź"""


def save_history(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(["Data", "Operacja", "Kwota"])
        writer.writerows([row["date"], row["kind"], f"{row['amount'] / 100:.2f}".replace(".", ",")] for row in rows)


def run(client: BankClient) -> None:
    while True:
        print(MENU)
        choice = input("Wybierz opcję: ").strip()
        if choice == "0":
            return
        if choice == "1":
            response = client.call("login", account=input("Numer konta: ").strip(), pin=getpass.getpass("PIN: "))
        elif choice == "2":
            response = client.call("balance")
        elif choice == "3":
            response = client.call("transfer", to=input("Na konto: ").strip(), amount=input("Kwota: "))
        elif choice in ("4", "5"):
            response = client.call("withdraw" if choice == "4" else "deposit", amount=input("Kwota: "))
        elif choice == "6":
            response = client.call("history")
            for row in response.data.get("history", []):
                sign = "-" if row["amount"] < 0 else "+"
                print(f"{row['date']}  {sign}{format_pln(abs(row['amount']))}  {row['kind']}")
        elif choice == "8":
            response = client.call("change_pin", old=getpass.getpass("Obecny PIN: "), new=getpass.getpass("Nowy PIN: "))
        elif choice == "9":
            response = client.call("history")
            if response.success:
                path = Path(input("Nazwa pliku [historia.csv]: ").strip() or "historia.csv")
                save_history(path, response.data["history"])
                print(f"Zapisano: {path}")
        elif choice == "7":
            response = client.call("logout")
        else:
            print("Nieprawidłowy wybór")
            continue
        if response.message:
            print(response.message)


def main() -> None:
    parser = argparse.ArgumentParser(description="Klient banku")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5555)
    parser.add_argument("--ca", help="certyfikat serwera, włącza TLS")
    args = parser.parse_args()
    try:
        client = BankClient(args.host, args.port, args.ca)
    except OSError as error:
        raise SystemExit(f"Brak połączenia z serwerem: {error}") from None
    try:
        run(client)
    except (EOFError, KeyboardInterrupt):
        print()
    except (OSError, ProtocolError) as error:
        print(f"Błąd połączenia: {error}")
    finally:
        client.close()


if __name__ == "__main__":
    main()
