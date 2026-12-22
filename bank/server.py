from __future__ import annotations

import argparse
import socketserver

from .database import BankDatabase, BankError, format_pln, to_grosze
from .protocol import ProtocolError, Request, Response, receive, send


class Session:
    def __init__(self, db: BankDatabase):
        self.db = db
        self.account: str | None = None

    def handle(self, request: Request) -> Response:
        try:
            if request.action == "login":
                number, pin = request.data.get("account"), request.data.get("pin")
                if not isinstance(number, str) or not isinstance(pin, str):
                    raise BankError("Podaj numer konta i PIN")
                self.account = None
                owner = self.db.login(number, pin)
                self.account = number
                return Response(True, f"Witaj, {owner}!")
            if self.account is None:
                raise BankError("Najpierw się zaloguj")
            return self._operation(request)
        except BankError as error:
            return Response(False, str(error))

    def _operation(self, request: Request) -> Response:
        if request.action == "logout":
            self.account = None
            return Response(True, "Wylogowano")
        if request.action == "history":
            rows = [{"date": d, "kind": k, "amount": a} for d, k, a in self.db.history(self.account)]
            return Response(True, data={"history": rows})
        if request.action in ("deposit", "withdraw", "transfer"):
            amount = to_grosze(request.data.get("amount"))
            if request.action == "transfer":
                self.db.transfer(self.account, str(request.data.get("to")), amount)
            else:
                getattr(self.db, request.action)(self.account, amount)
        elif request.action != "balance":
            raise BankError("Nieznana operacja")
        balance = self.db.balance(self.account)
        return Response(True, f"Saldo: {format_pln(balance)}", {"balance": balance})


class Handler(socketserver.StreamRequestHandler):
    timeout = 300

    def handle(self) -> None:
        session = Session(self.server.db)
        try:
            while (request := receive(self.rfile, Request)) is not None:
                send(self.wfile, session.handle(request))
        except ProtocolError as error:
            send(self.wfile, Response(False, str(error)))
        except OSError:
            pass


class BankServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address: tuple[str, int], db: BankDatabase):
        self.db = db
        super().__init__(address, Handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serwer banku")
    parser.add_argument("--port", type=int, default=5555)
    parser.add_argument("--db", default="bank.db")
    parser.add_argument("--demo", action="store_true", help="utwórz dwa konta testowe (PIN 1234)")
    args = parser.parse_args()
    db = BankDatabase(args.db)
    if args.demo:
        for name in ("Anna Testowa", "Jan Testowy"):
            print(f"{name}: konto {db.create_account(name, '1234', 100_000)}, PIN 1234")
    with BankServer(("127.0.0.1", args.port), db) as server:
        print(f"Serwer działa na 127.0.0.1:{args.port} (Ctrl+C kończy)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nZatrzymano")
    db.close()


if __name__ == "__main__":
    main()
