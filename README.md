# Symulator banku klient-serwer

Serwer TCP obsługujący wielu klientów naraz: logowanie, przelewy, historia i szyfrowane połączenie.

![Przykładowa sesja klienta](docs/screenshot.png)

## Funkcje

- logowanie PIN-em, saldo, wpłaty, wypłaty, przelewy i zmiana PIN-u
- historia operacji z zapisem do CSV
- opcjonalne szyfrowanie TLS

## Uruchomienie

```bash
python -m bank.server --demo     # terminal 1: tworzy dwa konta testowe
python -m bank.client            # terminal 2
```

Z szyfrowaniem:

```bash
openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
  -addext "keyUsage=critical,digitalSignature,keyCertSign" -keyout key.pem -out cert.pem
python -m bank.server --demo --cert cert.pem --key key.pem
python -m bank.client --ca cert.pem
```

## Jak to działa

Pierwsza wersja powstała w 2025 roku, a obecna to jej przebudowa pod kątem bezpieczeństwa.

| Pierwsza wersja | Teraz |
|---|---|
| hasła zapisane jawnym tekstem | PIN jako skrót scrypt z solą |
| klient podawał, z którego konta wypłacić | konto wynika z zalogowanej sesji |
| dowolna liczba prób logowania | blokada po 3 błędnych PIN-ach |
| kwoty jako `float` | grosze jako liczby całkowite |
| zapis do JSON bez blokady | SQLite i transakcje |
| `recv(1024)` mogło uciąć wiadomość | protokół: jedna linia to jedna wiadomość |
| brak szyfrowania | TLS, a poza `localhost` jest obowiązkowy |

```mermaid
sequenceDiagram
    Klient->>Serwer: {"action": "login", "data": {...}}
    Serwer-->>Klient: {"success": true}
    Klient->>Serwer: {"action": "transfer", "data": {"to": "...", "amount": "25,50"}}
    Serwer->>SQLite: obie zmiany w jednej transakcji
    Serwer-->>Klient: {"success": true, "message": "Saldo: ..."}
```

## Ograniczenia

To projekt do nauki, a nie system bankowy. Zablokowane konto można odblokować tylko w bazie, a historia pokazuje 10 ostatnich operacji.

## Testy

```bash
pip install pytest
python -m pytest
```

## Technologie

Python 3.11+ bez dodatkowych bibliotek, SQLite, pytest, Ruff, GitHub Actions.

---

[Więcej moich projektów](https://github.com/Kacpero1406)
