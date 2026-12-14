# Projekt grupowego podpisywania dokumentów

Ten plik opisuje wspólne ustalenia dotyczące aplikacji. Ma odpowiedzieć na cztery pytania:

1. Co właściwie budujemy?
2. Gdzie znajdują się klucze i do czego służy każdy z nich?
3. Jakie dane przesyłają między sobą aplikacje i serwer?
4. Jak krok po kroku wyglądają wszystkie najważniejsze scenariusze?

> **Stan projektu:** działa już lokalny mechanizm `generate → sign → verify`: generowanie klucza
> ECDSA, podział przez SSS, odtworzenie klucza, podpis i weryfikacja. Istnieje też szkielet
> serwera (FastAPI, SQLite i konta), ale jego adresy API nie są jeszcze zaimplementowane
> i częściowo odpowiadają poprzednim założeniom (sekcja 13). Demo zapisuje udziały
> w zaszyfrowanych plikach (sekcja 5.1). GUI, JWT, WebSocket, tworzenie klucza grupy i TLS
> pozostają do zrobienia.

### Najważniejsze zasady w minutę

-   **Nie ma administratora.** Każde konto ma takie same możliwości.
-   **Serwer jest zaufany i wykonuje operacje na kluczu grupy.** Generuje klucz, dzieli go,
    chwilowo zbiera udziały i tworzy podpis.
-   **Nie używamy kluczy tożsamości ani kopert ECDH.** Członkowie przesyłają udziały wyłącznie
    do serwera przez chronione połączenie TLS.
-   **Użytkownik ma jedno hasło logowania oraz osobne hasło do każdego udziału.**
-   **Udział jest zaszyfrowany na dysku użytkownika**, ale podczas generowania i podpisywania
    jest na krótko odszyfrowany w pamięci aplikacji i zaufanego serwera.
-   **Serwer nigdy nie zapisuje udziałów ani prywatnego klucza grupy w bazie lub pliku.**
-   **Wszyscy członkowie muszą być online tylko podczas tworzenia klucza grupy.** Przy
    późniejszym podpisywaniu odpowiadają wtedy, kiedy są dostępni.

## 1. Projekt w skrócie

Kilku członków grupy ma wspólnie podpisywać dokumenty. Żaden z nich nie przechowuje całego
klucza prywatnego grupy. Każdy dostaje tylko jeden **udział** tego klucza.

Dla grupy `k z n`:

-   `n` oznacza liczbę wszystkich udziałów, czyli liczbę członków grupy;
-   `k` oznacza minimalną liczbę udziałów potrzebnych do podpisania;
-   mniej niż `k` udziałów nie wystarcza do odtworzenia klucza;
-   przykładowo w grupie `3 z 5` dowolne trzy poprawne udziały pozwalają podpisać dokument.

Całą kryptografię klucza grupy wykonuje **serwer**. Członkowie nie komunikują się ze sobą
bezpośrednio: każdy rozmawia wyłącznie z serwerem.

Powstanie grupy:

```text
dowolny użytkownik proponuje grupę i zaprasza innych
        ↓
każdy zaproszony akceptuje zaproszenie
        ↓
założyciel grupy rozpoczyna generowanie, gdy wszyscy są online
        ↓
serwer generuje klucz grupy i dzieli go na udziały
        ↓
każdy członek pobiera swój udział, nadaje mu hasło i zapisuje go lokalnie
        ↓
serwer zapomina klucz prywatny i udziały, zostawia klucz publiczny
```

Podpis dokumentu:

```text
inicjator wybiera dokument i wysyła go razem ze swoim udziałem
        ↓
serwer przekazuje prośbę pozostałym członkom grupy
        ↓
członkowie oglądają dokument i zatwierdzają (wysyłając swój udział) albo odrzucają
        ↓
serwer zbiera k udziałów i chwilowo odtwarza klucz grupy
        ↓
serwer podpisuje dokument i usuwa klucz oraz udziały z pamięci
        ↓
podpis .sig trafia do wszystkich członków grupy
```

## 2. Kto co robi i komu ufamy

W systemie jest **jedna rola: użytkownik**. Nie ma administratora. Konta są predefiniowane
w bazie serwera.

### Użytkownik (członek grupy)

-   loguje się na swoje konto;
-   może zaproponować nową grupę i zaprosić do niej innych użytkowników;
-   akceptuje albo odrzuca zaproszenia do grup;
-   przechowuje lokalnie po jednym udziale dla każdej swojej grupy, każdy chroniony **osobnym hasłem**;
-   może rozpocząć podpis, zatwierdzić prośbę, odrzucić ją i zweryfikować gotowy podpis.

Grupa powstaje dopiero wtedy, gdy **wszyscy** zaproszeni ją zaakceptują. Każdy widzi listę
zaproszonych osób, więc nikt nie zostanie członkiem grupy bez swojej zgody, a jedna osoba
nie rozpocznie tworzenia klucza bez zgody pozostałych. Po zebraniu wszystkich zgód proces
uruchamia osoba, która utworzyła grupę, a klucz i udziały generuje serwer.

### Serwer

-   loguje użytkowników i sprawdza ich uprawnienia;
-   przechowuje konta, grupy, klucze publiczne grup, dokumenty, statusy próśb i podpisy;
-   generuje klucz grupy, dzieli go na udziały i przekazuje je członkom;
-   zbiera udziały przy podpisie, odtwarza klucz, podpisuje dokument i weryfikuje podpis;
-   przekazuje dane przez REST;
-   przez WebSocket wysyła tylko krótkie powiadomienia typu „odśwież listę”.

### Ważne założenie

**Ufamy serwerowi.** Serwer zna pełny klucz prywatny grupy podczas jego tworzenia i podczas
każdego podpisu. Nigdy jednak nie zapisuje go na dysku ani nie trzyma udziałów w bazie.
SSS chroni tu przed tym, że **jeden członek podpisze dokument sam**, oraz przed **trwałym
przechowywaniem pełnego klucza** w jednym miejscu.

## 3. Klucze, udziały i hasła

Nazwy są podobne, ale każdy element ma inne zadanie.

| Element                     | Zastosowanie                                      | Gdzie znajduje się sekret                                                              |
| --------------------------- | ------------------------------------------------- | -------------------------------------------------------------------------------------- |
| **Klucz grupy ECDSA P-256** | Podpisywanie dokumentów                           | W całości tylko chwilowo w pamięci serwera: podczas tworzenia klucza i podczas podpisu |
| **Udział SSS**              | Odtworzenie klucza grupy po zebraniu `k` udziałów | Zaszyfrowany u właściciela; odszyfrowany tylko chwilowo w pamięci aplikacji i serwera  |
| **Hasło udziału**           | Ochrona jednego pliku udziału na dysku            | Tylko w głowie użytkownika; klucz AES wyliczony z hasła nie jest zapisywany            |
| **Certyfikat i klucz TLS**  | Szyfrowanie połączenia klient–serwer              | Klucz prywatny w plikach serwera; certyfikat (jawny) w serwerze i w każdym kliencie    |
| **Sekret JWT**              | Podpisywanie tokenów logowania                    | Tylko w konfiguracji serwera                                                           |
| **Hash hasła logowania**    | Sprawdzenie hasła przy logowaniu                  | W bazie serwera; to hash Argon2id, a nie klucz szyfrujący                              |

### 3.1. Klucz grupy

To para ECDSA na krzywej P-256:

-   **klucz prywatny** podpisuje dokumenty;
-   **klucz publiczny** sprawdza podpisy.

Serwer generuje klucz prywatny podczas tworzenia klucza grupy i od razu dzieli jego liczbę przez
Shamir Secret Sharing na `n` udziałów. Podczas podpisu `k` udziałów odtwarza tę liczbę tylko
na czas wykonania operacji ECDSA.

Klucz publiczny nie jest tajny. Znajduje się:

-   w bazie serwera przy grupie;
-   opcjonalnie w wyeksportowanym pliku `.pem`, np. do weryfikacji poza aplikacją.

`key_id` grupy to odcisk (fingerprint) SHA-256 jej klucza publicznego. Udziały tej samej
grupy mają ten sam `key_id`. Serwer generuje nowy klucz dla każdej grupy i nigdy nie dzieli
tego samego klucza drugi raz, więc `key_id` jednoznacznie wskazuje zarówno klucz, jak
i zestaw udziałów.

### 3.2. Udział SSS

Udział jest punktem `(x, y)` wraz z metadanymi:

```text
curve, field, format, key_id, threshold, version, x, y
```

Jeden udział nie jest „kawałkiem pliku”, który można ręcznie skleić z innymi. Program
odtwarza klucz matematycznie dopiero po otrzymaniu co najmniej `k` pasujących udziałów.
Technicznie wykorzystuje do tego interpolację w ciele o module równym rzędowi grupy
krzywej ECDSA.

Współrzędna `y` jest tajna. Współrzędna `x` nie jest tajna, dlatego serwer zapisuje w bazie,
która wartość `x` została przypisana danemu użytkownikowi. Przy podpisywaniu serwer sprawdza,
czy zalogowany użytkownik przesłał udział z przypisanym mu `x`. Nie dowodzi to jeszcze, że
wartość `y` jest poprawna — pełną zgodność serwer potwierdzi dopiero po odtworzeniu klucza
i porównaniu go z publicznym kluczem grupy.

Udział jest zapisywany na dysku wyłącznie w zaszyfrowanym pliku (sekcja 5). Tak robi już
kod demonstracyjny; jawny format JSON pozostaje tylko wewnątrz szyfrogramu.

### 3.3. Hasło udziału

**Każdy udział ma własne hasło.** Użytkownik ustawia je przy pierwszym zapisie udziału,
a potem podaje za każdym razem, gdy chce użyć tego udziału: przy rozpoczęciu podpisu
lub zatwierdzaniu prośby.

```text
hasło udziału + losowa sól (osobna dla każdego pliku)
        ↓ Argon2id (t = 3, 64 MiB, p = 4)
klucz AES-256
        ↓ AES-GCM
zaszyfrowany plik udziału
```

Hasło udziału **nigdy nie trafia do serwera**. Poznanie hasła do jednego udziału nie daje
dostępu do pozostałych. Sól i `nonce` (jednorazowa wartość potrzebna do szyfrowania) zapisujemy
jawnie obok szyfrogramu; nie są sekretami. AES-GCM wykrywa również zmianę zaszyfrowanego pliku.

Każdy użytkownik ma więc:

1. **jedno hasło logowania** — serwer sprawdza je podczas logowania i wydaje na tej podstawie JWT;
2. **po jednym haśle na każdy swój udział** — używane wyłącznie lokalnie.

### 3.4. TLS

Połączenie klient–serwer (REST i WebSocket) używa **HTTPS/WSS**. W nowym modelu udziały
są przesyłane między członkiem a serwerem, więc TLS jest **wymagany**, a nie opcjonalny.

W trakcie nawiązywania połączenia biblioteka TLS bezpiecznie uzgadnia klucze sesyjne,
a następnie szyfruje cały ruch i wykrywa próby jego zmiany. Konkretny zestaw algorytmów
wybiera biblioteka TLS. Nie piszemy własnego mechanizmu wymiany kluczy.

Serwer w sieci lokalnej używa certyfikatu self-signed. Klient **musi ufać tylko temu
konkretnemu certyfikatowi** (przypięcie certyfikatu). Wyłączenie weryfikacji certyfikatu
zostawiłoby szyfrowanie, ale pozwoliłoby dowolnej osobie w sieci podszyć się pod serwer.

### 3.5. JWT i hasło logowania

Po poprawnym logowaniu serwer wystawia krótko żyjący token JWT podpisany swoim sekretem
HMAC-SHA256. Klient wysyła token przy każdym żądaniu REST i przy otwieraniu WebSocketu.

JWT mówi serwerowi, **kto wykonuje akcję**. Nie szyfruje ani hasła, ani danych. Poufność
zapewnia TLS.

## 4. Gdzie znajdują się dane

### Na komputerze użytkownika

```text
QSettings:
  adres serwera

certyfikat serwera:
  plik dołączony do aplikacji, używany do przypięcia TLS

zaszyfrowany plik dla każdej grupy:
  jawnie: format, wersja, key_id, etykieta, parametry KDF z solą, nonce
  zaszyfrowane: udział SSS
```

### Na serwerze (dysk i baza)

```text
konta i hashe haseł logowania
grupy, członkowie, statusy zaproszeń, progi k z n
współrzędna x udziału każdego członka
publiczne klucze grup i key_id
dokumenty oczekujące na podpis
decyzje członków i statusy próśb
gotowe podpisy
```

### Na serwerze tylko w pamięci operacyjnej

```text
nowe udziały, dopóki wszyscy członkowie nie potwierdzą ich zapisania
udziały przesłane przy podpisie, do chwili zebrania progu albo zakończenia prośby
pełny klucz prywatny grupy, tylko na czas generowania albo podpisu
```

### Czego serwer nie powinien mieć na dysku

-   haseł logowania w postaci jawnej;
-   haseł udziałów ani kluczy z nich wyliczonych;
-   udziałów SSS;
-   pełnego klucza prywatnego grupy.

## 5. Jak zapisujemy i przesyłamy udział

### 5.1. Format pliku udziału

```json
{
    "format": "sss-share-encrypted",
    "version": 1,
    "key_id": "<odcisk klucza grupy>",
    "label": "<nazwa nadana przez użytkownika>",
    "kdf": {
        "name": "argon2id",
        "salt": "<base64>",
        "time_cost": 3,
        "memory_cost": 65536,
        "parallelism": 4
    },
    "cipher": { "name": "AES-256-GCM", "nonce": "<base64>" },
    "ciphertext": "<zaszyfrowany JSON udziału i tag GCM w base64>"
}
```

-   **Jawne są tylko metadane.** Dzięki `key_id` i `label` aplikacja pokazuje listę udziałów
    i dopasowuje udział do prośby bez pytania o hasło.
-   **Etykieta nie może zawierać znaków niewidocznych ani zmieniających wyświetlanie tekstu**
    (znaki sterujące, formatujące — np. odwrócenie kierunku tekstu czy znaki o zerowej
    szerokości — oraz separatory wierszy i akapitów). Aplikacja pokazuje ją jeszcze przed
    odszyfrowaniem, więc nie może dać się nią oszukać co do tego, jaki to udział.
-   **Hasło jest normalizowane do postaci Unicode NFC** przed wyliczeniem klucza i ma co
    najmniej 8 znaków liczonych po normalizacji. To samo hasło wpisane na różnych systemach
    daje więc ten sam klucz.
-   **W środku `ciphertext` jest cały dotychczasowy JSON udziału** (`curve`, `field`, `format`,
    `key_id`, `threshold`, `version`, `x`, `y`).
-   **Pola jawne są chronione przez AES-GCM jako AAD** (dodatkowe dane sprawdzane przy
    odszyfrowaniu). Nie są ukryte, ale każda ich zmiana spowoduje błąd.
-   **Plik nie zawiera danych użytkownika.** Tożsamość wynika z logowania (JWT), a przypisanie
    udziału do użytkownika serwer zna z bazy.

### 5.2. Wysłanie udziału przez sieć

**Każde żądanie REST rozpoczyna aplikacja użytkownika.** Serwer nie łączy się bezpośrednio
z komputerem członka, nie wysyła żądań na jego adres IP i nie czeka na połączenie zwrotne.

Przy tworzeniu klucza grupy:

1. Aplikacja użytkownika wcześniej otworzyła połączenie WebSocket z serwerem.
2. Serwer wysyła przez to istniejące połączenie krótkie powiadomienie `share_ready`.
3. Aplikacja użytkownika wykonuje `GET /groups/{id}/my-share`.
4. Serwer zwraca udział w odpowiedzi na to żądanie.

Przy podpisywaniu aplikacja użytkownika sama wysyła udział przez `POST /sign-requests`
albo `POST /sign-requests/{id}/approve`.

W obu przypadkach udział jest przesyłany przez połączenie TLS rozpoczęte przez klienta.
Serwer rozpoznaje użytkownika na podstawie JWT, a nie adresu IP.

-   Przy tworzeniu klucza serwer wysyła nowy udział ze swojej pamięci. Po odebraniu użytkownik
    ustawia hasło, a aplikacja szyfruje udział przed zapisaniem go na dysku.
-   Przy podpisywaniu aplikacja odszyfrowuje zapisany udział jego hasłem i wysyła go do serwera.
    Hasło pozostaje na komputerze użytkownika.

TLS szyfruje całe połączenie na czas przesyłania. Serwer widzi odszyfrowany udział w pamięci,
ponieważ musi użyć go do odtworzenia klucza, ale nie zapisuje go w bazie ani w pliku.

## 6. Zasady komunikacji

### REST

REST to zwykłe żądania klienta do serwera i odpowiedzi serwera. W ten sposób obsługujemy
logowanie, listy, zaproszenia, dokumenty, udziały, decyzje i podpisy. Zwykłe dane trafiają
do bazy. Udziały są wyjątkiem — pozostają wyłącznie w pamięci serwera.

### WebSocket

WebSocket utrzymuje stałe połączenie, dzięki któremu serwer może od razu powiadomić
aplikację o zmianie. Nie przesyła dokumentów ani udziałów, tylko krótkie komunikaty:

```text
group_invitation
group_declined
group_ready
share_ready
group_active
group_failed
sign_request_new
sign_request_approval
sign_request_rejected
sign_request_completed
sign_request_cancelled
user_online
user_offline
```

Po zdarzeniu klient wykonuje zwykły `GET` i pobiera aktualny stan. Dzięki temu utrata
powiadomienia niczego nie niszczy.

Dodatkowo serwer korzysta z otwartych połączeń WebSocket, żeby wiedzieć, kto jest online.
Wszyscy muszą być online, zanim serwer utworzy klucz grupy (sekcja 7.5).

### Co serwer sprawdza przy każdym żądaniu

Serwer sprawdza dla każdego żądania:

-   czy JWT jest poprawny i nie wygasł;
-   czy użytkownik należy do danej grupy;
-   czy odpowiada na zaproszenie, które zostało wysłane do niego;
-   czy tworzenie klucza uruchamia osoba, która założyła grupę;
-   czy nowy udział pobiera jego właściciel i czy robi to w odpowiednim momencie;
-   czy przesłany udział ma `key_id` danej grupy i `x` przypisany zalogowanemu użytkownikowi;
-   czy odpowiedź dotyczy aktywnej prośby;
-   czy użytkownik nie odpowiedział już wcześniej.

Klient nie jest źródłem prawdy w sprawie uprawnień. Ukrycie przycisku w GUI nie zastępuje
kontroli po stronie serwera.

## 7. Scenariusze krok po kroku

### 7.1. Konfiguracja adresu serwera

1. Użytkownik wpisuje IP i port, np. `192.168.1.100:8000`.
2. Aplikacja zapisuje adres w `QSettings`.
3. Klient łączy się przez HTTPS i sprawdza certyfikat serwera z przypiętym plikiem.
4. Przy kolejnych uruchomieniach adres jest uzupełniany automatycznie.

### 7.2. Logowanie

1. Klient wysyła login i hasło przez `POST /auth/login`.
2. Serwer porównuje hasło z hashem Argon2id.
3. Serwer zwraca JWT.
4. Klient pobiera `GET /me`, a następnie listę grup i próśb.
5. Klient otwiera WebSocket uwierzytelniony JWT.
6. Niepoprawne dane kończą się błędem bez ujawniania, czy istnieje dany login.

Nie ma żadnej „pierwszej konfiguracji” urządzenia. Użytkownik nie generuje żadnych kluczy.

### 7.3. Zaproponowanie grupy

1. Użytkownik wybiera nazwę grupy, zaprasza innych użytkowników i ustala próg `k`.
2. Osoba tworząca grupę jest automatycznie jej członkiem i nie musi akceptować własnego zaproszenia.
3. Serwer sprawdza `2 ≤ k ≤ n` oraz to, że wszyscy zaproszeni istnieją.
4. `POST /groups` tworzy grupę ze statusem `proposed`.
5. Zaproszeni dostają zdarzenie `group_invitation`.

### 7.4. Odpowiedź na zaproszenie

1. Zaproszony widzi nazwę grupy, jej założyciela, pełną listę członków i próg.
2. Wybiera „Akceptuj” (`POST /groups/{id}/accept`) albo „Odrzuć” (`POST /groups/{id}/decline`).
3. Jedno odrzucenie kończy propozycję: grupa dostaje status `declined`, a członkowie zdarzenie
   `group_declined`.
4. Gdy zaakceptują wszyscy, grupa dostaje status `ready`, a jej założyciel zdarzenie `group_ready`.

### 7.5. Utworzenie klucza i udziałów grupy

Ten proces wymaga, żeby **wszyscy członkowie byli online**. Dzięki temu serwer nie musi
zapisywać udziałów na dysku i czekać, aż nieobecne osoby się zalogują.

1. Założyciel grupy klika „Generuj klucz” (`POST /groups/{id}/generate`).
2. Serwer sprawdza, czy grupa ma status `ready` (albo `failed` przy ponownej próbie)
   i czy wszyscy członkowie mają otwarte połączenie WebSocket.
3. Serwer generuje parę ECDSA P-256 i liczy `key_id`.
4. Dzieli liczbę prywatną na `n` udziałów z progiem `k`.
5. Zapisuje w bazie klucz publiczny, `key_id` oraz `x` udziału każdego członka.
6. Udziały pozostają w pamięci serwera, a pełny klucz prywatny nie jest już potrzebny.
7. Ustawia status `generating` i wysyła członkom zdarzenie `share_ready`.
8. Każdy członek wykonuje scenariusz 7.6.
9. Gdy wszyscy potwierdzą zapis, serwer usuwa udziały z pamięci i ustawia status `active`.

Jeśli w ustalonym czasie (np. 2 minuty) nie wszyscy potwierdzą zapis albo ktoś się rozłączy,
serwer **przerywa tworzenie klucza**: usuwa udziały z pamięci, ustawia status `failed`
i wysyła `group_failed`. Klucz nie był jeszcze używany, więc można bezpiecznie zacząć od
nowa. Założyciel grupy może ponownie kliknąć „Generuj klucz”; serwer stworzy wtedy nowy
klucz i nowe udziały.

### 7.6. Odebranie udziału

1. Członek dostaje `share_ready`.
2. Pobiera swój udział przez `GET /groups/{id}/my-share`.
3. Ustawia **nowe hasło dla tego udziału** i opcjonalnie etykietę.
4. Aplikacja szyfruje udział i zapisuje plik lokalnie (sekcja 5.1).
5. Dopiero po udanym zapisie wysyła `POST /groups/{id}/shares/ack`.

Po zdarzeniu `group_failed` aplikacja usuwa zapisany przed chwilą udział, ponieważ tworzenie
klucza nie zostało ukończone i grupa nie będzie z niego korzystać.

### 7.7. Rozpoczęcie podpisu

1. Inicjator wybiera plik udziału. Po `key_id` aplikacja wie, której grupy dotyczy.
2. Wybiera dokument. Aplikacja wczytuje dokładne bajty pliku i liczy jego skrót SHA-256.
3. Inicjator podaje **hasło tego udziału**, a aplikacja odszyfrowuje udział.
4. `POST /sign-requests` wysyła identyfikator grupy, nazwę, skrót SHA-256, cały dokument i udział.
5. Serwer sprawdza udział (sekcja 6) i trzyma go w pamięci.
6. Zapisuje prośbę ze statusem `pending` i wysyła pozostałym członkom `sign_request_new`.

Udział inicjatora liczy się do progu. Dla progu `k` potrzeba jeszcze `k - 1` zatwierdzeń.
Inicjator nie musi pozostawać online: podpis wykona serwer.

### 7.8. Obejrzenie prośby

1. Członek pobiera szczegóły przez `GET /sign-requests/{id}`.
2. Widzi inicjatora, grupę, nazwę, datę, skrót SHA-256 i zawartość dokumentu.
3. Aplikacja ponownie liczy skrót pobranego pliku.
4. Jeśli skróty się nie zgadzają, blokuje zatwierdzenie i pokazuje informację, że dokument
   został zmieniony lub uszkodzony.
5. Użytkownik świadomie wybiera „Zatwierdź” albo „Odrzuć”.

Nie wolno zatwierdzać dokumentu wyłącznie na podstawie nazwy pliku i jego skrótu.

### 7.9. Zatwierdzenie

1. Aplikacja wybiera plik udziału o `key_id` tej grupy.
2. Zatwierdzający podaje **hasło tego udziału**, a aplikacja odszyfrowuje udział.
3. `POST /sign-requests/{id}/approve` wysyła udział.
4. Serwer sprawdza udział, trzyma go w pamięci i zapisuje decyzję.
5. Serwer powiadamia inicjatora zdarzeniem `sign_request_approval`.
6. Jawny udział nie trafia do logów ani bazy serwera.

Ponowne zatwierdzenie tej samej prośby przez tę samą osobę jest odrzucane.

### 7.10. Odrzucenie

1. Użytkownik wybiera „Odrzuć” i opcjonalnie podaje krótki powód.
2. `POST /sign-requests/{id}/reject` zapisuje decyzję.
3. Serwer powiadamia inicjatora.
4. Jedno odrzucenie nie kończy automatycznie prośby, jeśli nadal można zebrać próg.
5. Gdy liczba możliwych udziałów spadnie poniżej `k`, status zmienia się na `failed`,
   a serwer usuwa zebrane udziały z pamięci.

### 7.11. Podpis na serwerze

Gdy serwer ma w pamięci `k` udziałów danej prośby:

1. Uruchamia `reconstruct_secret()`.
2. Tworzy obiekt klucza przez `int_to_private_key()`.
3. `validate_private_key()` porównuje go z publicznym kluczem grupy.
4. Podpisuje dokładne bajty dokumentu funkcją ECDSA/SHA-256.
5. Sprawdza podpis przez `verify()`.
6. Zapisuje podpis DER w bazie i ustawia status `completed`.
7. Usuwa z pamięci udziały i odtworzony klucz na tyle, na ile pozwala Python.
8. Wysyła **wszystkim członkom grupy** zdarzenie `sign_request_completed`.

Jeśli `validate_private_key()` zgłosi niezgodność (ktoś przysłał uszkodzony udział), prośba
dostaje status `failed`, a udziały są usuwane z pamięci.

Python nie gwarantuje fizycznego wyzerowania pamięci. Aplikacja może więc usunąć obiekty
z kluczem i udziałami, ale nie ma pewności, że ich bajty zostaną natychmiast nadpisane.

### 7.12. Zapis gotowego podpisu

1. Każdy członek grupy może pobrać podpis przez `GET /sign-requests/{id}/signature`.
2. Zapisuje go jako osobny plik, np. `umowa.pdf.sig`.
3. Oryginalny dokument nie jest modyfikowany.
4. Klucz publiczny grupy można wyeksportować jako `.pem`.

### 7.13. Weryfikacja podpisu

Weryfikacja nie wymaga konta, udziałów ani klucza prywatnego:

```text
dokument + podpis .sig + zaufany klucz publiczny grupy
        ↓
ECDSA/SHA-256 verify
        ↓
podpis poprawny albo niepoprawny
```

Zmiana choćby jednego bajtu dokumentu, podpis z innego klucza albo uszkodzony DER daje wynik
„niepoprawny”.

### 7.14. Użytkownik był offline

-   **Zaproszenia i prośby o podpis** czekają w bazie. Po zalogowaniu klient wykonuje zwykłe
    żądania `GET` i obsługuje je normalnie.
-   **Utworzenie klucza grupy** nie może się rozpocząć, dopóki wszyscy członkowie nie są online.

WebSocket jest wygodnym dzwonkiem, a nie kanałem dostawy danych.

### 7.15. Utrata połączenia lub restart serwera

-   przerwane `GET` można bezpiecznie ponowić;
-   operacje `POST` powinny używać ograniczeń unikalności, aby ponowienie nie utworzyło drugiej
    decyzji, grupy albo prośby;
-   rozłączenie członka podczas tworzenia klucza kończy ten proces statusem `failed`;
-   restart serwera usuwa udziały z pamięci: trwające tworzenie klucza oraz oczekujące prośby
    o podpis dostają status `failed`; trzeba rozpocząć je ponownie.

### 7.16. Anulowanie prośby

1. Tylko inicjator może anulować aktywną prośbę.
2. Serwer ustawia status `cancelled`.
3. Kolejne odpowiedzi są odrzucane.
4. Serwer usuwa zebrane udziały z pamięci.
5. Członkowie dostają `sign_request_cancelled`.

### 7.17. Utrata pliku udziału lub jego hasła

Bez pliku udziału albo jego hasła członek nie może już używać tego udziału. Odzyskiwanie
i ponowna dystrybucja nie są zaprojektowane. Jeśli grupa straci tyle udziałów, że zostanie
ich mniej niż `k`, podpisywanie tym kluczem nie będzie już możliwe i trzeba utworzyć nową grupę.

## 8. Planowane adresy REST i WebSocket

Poniższa lista opisuje planowany interfejs. Nazwy mogą zmienić się podczas implementacji,
ale przeznaczenie poszczególnych adresów powinno zostać takie samo.

```text
# Sesja i konto
POST   /auth/login
GET    /me

# Użytkownicy
GET    /users                            lista do zapraszania

# Grupy
POST   /groups                           propozycja grupy
GET    /groups
GET    /groups/{id}
POST   /groups/{id}/accept
POST   /groups/{id}/decline
POST   /groups/{id}/generate             utworzenie klucza, tylko założyciel grupy
GET    /groups/{id}/my-share             pobranie nowego udziału podczas tworzenia klucza
POST   /groups/{id}/shares/ack

# Prośby o podpis
POST   /sign-requests                    dokument + udział inicjatora
GET    /sign-requests?role=incoming|mine
GET    /sign-requests/{id}
POST   /sign-requests/{id}/approve       udział zatwierdzającego
POST   /sign-requests/{id}/reject
POST   /sign-requests/{id}/cancel
GET    /sign-requests/{id}/signature

# Powiadomienia
WS     /ws
```

Token lepiej przekazywać WebSocketowi w bezpiecznym mechanizmie uzgodnionym przez klienta
i serwer, a nie zapisywać go w adresie URL, ponieważ adresy często trafiają do logów.

Wszystkie ciała żądań są w JSON-ie. Dokument i podpis są przesyłane jako base64 (tak działa
już szkielet serwera). Udział jest przesyłany jako JSON w dotychczasowym formacie.

## 9. Szkic bazy danych

```text
users
  id, username, password_hash

groups
  id, name, threshold, public_key_pem, key_id, status, created_by, created_at

group_members
  group_id, user_id, invitation_status, share_x, share_status

sign_requests
  id, group_id, initiator_id, doc_name, doc_sha256,
  doc_content, status, signature, created_at

sign_responses
  request_id, user_id, decision, reason, created_at
```

Ważne ograniczenia:

-   `(group_id, user_id)` jest unikalne;
-   `(request_id, user_id)` jest unikalne;
-   `share_x` jest jawne i służy do sprawdzenia właściciela udziału;
-   baza nie przechowuje haseł udziałów, udziałów ani pełnego klucza prywatnego grupy.

## 10. Ekrany aplikacji

Wszyscy użytkownicy widzą te same ekrany.

### Przed zalogowaniem

-   **Połączenie i logowanie** — adres serwera, login, hasło.

### Po zalogowaniu

-   **Moje grupy** — lista grup ze statusem; zaproszenia z przyciskami „Akceptuj” i „Odrzuć”;
    przycisk „Generuj klucz” u założyciela grupy w stanie `ready`; postęp tworzenia klucza;
    eksport klucza publicznego;
-   **Nowa grupa** — nazwa, wybór zaproszonych użytkowników, próg `k`;
-   **Moje udziały** — lokalne pliki udziałów (etykieta, grupa, `key_id`), bez pytania o hasła;
-   **Nowy podpis** — wybór udziału i pliku, hasło udziału, wysłanie prośby, postęp, anulowanie;
-   **Prośby do mnie** — dane inicjatora, podgląd dokumentu, hash, zatwierdzenie lub odrzucenie;
-   **Historia** — wysłane i obsłużone prośby, pobieranie podpisów;
-   **Weryfikacja** — dokument, `.sig`, publiczny klucz grupy i wynik.

## 11. Statusy

### Grupa

```text
proposed → ready → generating → active
   ↘ declined          ↘ failed → (ponowna próba) generating
```

-   `proposed` — grupa zaproponowana, nie wszyscy zaakceptowali;
-   `declined` — ktoś odrzucił zaproszenie; status końcowy;
-   `ready` — wszyscy zaakceptowali, można utworzyć klucz grupy;
-   `generating` — serwer tworzy klucz i czeka, aż wszyscy zapiszą swoje udziały;
-   `active` — wszyscy zapisali udziały, grupa może podpisywać;
-   `failed` — tworzenie klucza nie powiodło się; można spróbować ponownie.

### Zaproszenie członka

```text
pending → accepted
       ↘ declined
```

### Udział członka

```text
awaiting → saved
```

### Prośba o podpis

```text
pending → completed
       ↘ failed
       ↘ cancelled
       ↘ expired
```

Serwer przyjmuje decyzje tylko dla `pending`. Status końcowy jest nieodwracalny.

## 12. Ustalone technologie

| Obszar                      | Wybór                                                        |
| --------------------------- | ------------------------------------------------------------ |
| Język                       | Python 3.12+                                                 |
| GUI                         | PySide6 / Qt 6                                               |
| Serwer                      | FastAPI + Uvicorn                                            |
| Baza                        | SQLite + SQLAlchemy                                          |
| Komunikacja                 | REST + WebSocket                                             |
| Ochrona transmisji          | TLS (HTTPS/WSS), certyfikat self-signed przypięty w kliencie |
| Sesja                       | JWT HS256                                                    |
| Hasła logowania             | Argon2id                                                     |
| Szyfrowanie plików udziałów | Argon2id albo scrypt + AES-256-GCM, osobne hasło na udział   |
| Biblioteka kryptograficzna  | `cryptography`                                               |
| Podpis                      | ECDSA P-256 + SHA-256, format DER                            |
| Podział klucza              | Shamir Secret Sharing                                        |
| Testy                       | pytest                                                       |

Własnego ECDH nie implementujemy. Uzgodnienie klucza sesyjnego wykonuje TLS.

PySide6 wybraliśmy ze względu na licencję LGPL, `QtWebSockets`, `QSettings` oraz wygodne
tworzenie tabel, list i okien dialogowych.

## 13. Co już działa w repozytorium

Gotowe i przetestowane są:

-   generowanie par ECDSA;
-   obliczanie odcisku klucza publicznego;
-   podział klucza przez SSS i jego późniejsze odtworzenie;
-   serializacja udziału do JSON;
-   podpis ECDSA/SHA-256 i weryfikacja;
-   import i eksport publicznych kluczy, podpisów i jawnych udziałów;
-   demonstracyjny przepływ CLI opisany w `README.md`.

Istnieje szkielet serwera w `server/`:

-   aplikacja FastAPI z konfiguracją z `server/.env`;
-   połączenie z SQLite i modele tabel;
-   predefiniowane konta z hasłami Argon2id;
-   schematy żądań i odpowiedzi;
-   przygotowane adresy API, które na razie zwracają kod `501 Not Implemented`.

Szkielet serwera odpowiada jeszcze **poprzedniemu modelowi** i wymaga dostosowania:

-   usunięcie roli admina, kluczy tożsamości i kopert z modeli, schematów i adresów API;
-   dodanie zaproszeń, `share_x`, nowych statusów grupy i adresów do tworzenia klucza;
-   przesyłanie udziału zamiast koperty w prośbach o podpis i usunięcie `/complete` oraz `/audit`.

Nie są jeszcze gotowe:

-   aplikacja PySide6;
-   logowanie oraz JWT;
-   WebSocket;
-   tworzenie klucza grupy i podpis po stronie serwera;
-   szyfrowany zapis udziałów z osobnym hasłem;
-   konfiguracja TLS i przypięcie certyfikatu w kliencie;
-   pełna integracja scenariuszy z sekcji 7.

## 14. Bezpieczeństwo i znane ograniczenia

1. **Serwer musi być zaufany.** Zna pełny klucz podczas jego tworzenia i każdego podpisu.
   Przejęcie działającego serwera oznacza możliwość przejęcia kluczy grup.
2. **Pełny klucz jest na chwilę odtwarzany.** Nie używamy protokołu, w którym każdy podpisuje
   swoją częścią bez składania klucza w całość (threshold ECDSA/MPC).
3. **Python nie gwarantuje natychmiastowego wymazania sekretów z pamięci.**
4. **Serwer widzi odszyfrowane udziały w pamięci** podczas tworzenia klucza i zbierania podpisu.
5. **TLS jest wymagany.** Bez TLS hasło logowania, JWT i udziały idą przez sieć jawnie.
   Bez przypięcia certyfikatu ktoś w sieci mógłby podszyć się pod serwer (atak MitM).
6. **Restart serwera przerywa tworzenie kluczy i oczekujące prośby**, bo udziały są tylko
   w pamięci.
7. **Uszkodzony udział psuje prośbę.** Jeśli członek prześle błędne `y`, serwer wykryje to
   dopiero przy `validate_private_key()` i nie wie, kto przysłał błędny udział.
8. **Dokumenty leżą na serwerze jawnie.** Projekt chroni udziały, ale nie treść podpisywanych
   dokumentów.
9. **Brak odzyskiwania udziałów.** Utrata pliku udziału lub jego hasła oznacza utratę udziału.
10. **Brak limitu dokumentu.** Serwer i klient muszą ustalić maksymalny rozmiar pliku.
11. **Brak panelu administratora.** Konta są predefiniowane w bazie; nie ma ekranu do
    zarządzania nimi.

## 15. Decyzje do zamknięcia przed integracją

-   Argon2id czy scrypt dla haseł udziałów oraz parametry KDF;
-   jak generujemy certyfikat TLS i jak dołączamy go do klienta;
-   limit czasu na utworzenie klucza grupy i zapisanie udziałów;
-   czas ważności JWT i sposób ponownego logowania;
-   limit wielkości dokumentu oraz czas wygaśnięcia prośby;
-   polityka po utracie udziału.

Do czasu podjęcia tych decyzji nie należy utrwalać odpowiadających im formatów w bazie
ani w plikach, bo późniejsza migracja będzie niepotrzebnie trudna.

### Podjęte decyzje

-   **Moduły kryptograficzne** (SSS, klucze, podpis i weryfikacja, format JSON udziału) leżą
    w `common/crypto/`, bo korzystają z nich zarówno serwer, jak i klient. Zapis i odczyt
    plików na komputerze użytkownika zostaje w `client/app/storage/`. Pełny układ katalogów
    opisuje sekcja „Project structure” w `README.md`.
