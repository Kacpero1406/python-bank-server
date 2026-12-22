# Symulator banku klient-serwer

Serwer TCP w Pythonie obsługujący wielu klientów naraz: logowanie, saldo, wpłaty, wypłaty, przelewy i historia. Pierwsza wersja powstała w 2025 roku, a obecna to jej przebudowa pod kątem bezpieczeństwa.

```bash
python -m bank.server --demo     # terminal 1: tworzy dwa konta testowe
python -m bank.client            # terminal 2
```

## Co zmieniła przebudowa

| Pierwsza wersja | Teraz |
|---|---|
| hasła zapisane jawnym tekstem | PIN jako skrót scrypt z solą |
| klient podawał, z którego konta wypłacić | konto wynika z zalogowanej sesji |
| dowolna liczba prób logowania | blokada po 3 błędnych PIN-ach |
| kwoty jako `float` | grosze jako liczby całkowite |
| zapis do JSON bez blokady | SQLite i transakcje |
| `recv(1024)` mogło uciąć wiadomość | protokół: jedna linia to jedna wiadomość |

```mermaid
sequenceDiagram
    Klient->>Serwer: {"action": "login", "data": {...}}
    Serwer-->>Klient: {"success": true}
    Klient->>Serwer: {"action": "transfer", "data": {"to": "...", "amount": "25,50"}}
    Serwer->>SQLite: obie zmiany w jednej transakcji
    Serwer-->>Klient: {"success": true, "message": "Saldo: ..."}
```

**Ograniczenia:** połączenie nie jest szyfrowane (brak TLS), dlatego serwer słucha tylko na `127.0.0.1`.

## Testy

```bash
pip install pytest
python -m pytest
```

Testy obejmują między innymi 20 równoległych wypłat z jednego konta i próbę użycia cudzego konta.
