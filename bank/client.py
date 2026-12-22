from __future__ import annotations

import argparse
import getpass
import socket

from .database import format_pln
from .protocol import ProtocolError, Request, Response, receive, send


class BankClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 5555):
        self._socket = socket.create_connection((host, port), timeout=10)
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
5. Wpłata    6. Historia  7. Wyloguj   0. Wyjdź"""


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
    args = parser.parse_args()
    try:
        client = BankClient(args.host, args.port)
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
