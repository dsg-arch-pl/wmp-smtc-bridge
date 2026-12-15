[![WMP-SMTC Bridge: przed i po](docs/overview.pl.png)](docs/overview.pl.png)

<p align="center">
  <a href="https://ko-fi.com/dsg_pl"><img src="https://ko-fi.com/img/githubbutton_sm.svg" alt="Wesprzyj mnie na Ko-fi"></a>
</p>

# <img src="docs/icon.png" alt="" height="40" align="absmiddle"> WMP → SMTC Bridge

[🇬🇧 English](README.md) · 🇵🇱 Polski

Pokazuje, co gra w **starszym Windows Media Playerze** (`wmplayer.exe`), w **klasycznym Winampie**, w **WACUP** albo w innym starym odtwarzaczu muzyki (**foobar2000, MusicBee, XMPlay**) — tytuł, wykonawcę, album, okładkę i działający pasek postępu — w nowoczesnych kontrolkach multimediów Windows, a także pozwala sterować odtwarzaczem z drugiej strony (play/pauza, następny/poprzedni, przewijanie tam, gdzie odtwarzacz na to pozwala).

Stare odtwarzacze nie dają Windowsowi nic albo tylko pustą, automatycznie wygenerowaną sesję multimedialną (widać ją jako *„Nieznana aplikacja"* bez żadnych metadanych). Ten mały program w tle odczytuje stan odtwarzacza i publikuje prawdziwą sesję **System Media Transport Controls (SMTC)**, więc wszystko, co czyta SMTC, widzi prawdziwe dane: panel multimediów i ekran blokady Windows 11, dashboardy, aplikacje zdalnego sterowania, telefon.

> **Wersja 2 to natywne przepisanie.** Czyste C++ na API Windows zamiast Pythona: jeden malutki exe, ułamek pamięci, brak rozpakowywania przy starcie. Wersja Pythonowa (1.x) została w [`legacy-python/`](legacy-python/) i w wydaniach 1.x. **2.0.0-beta.1:** Winamp i WACUP są przetestowane; Windows Media Player i odtwarzacze generyczne (foobar2000, MusicBee, XMPlay) to nowy kod, który jest jeszcze weryfikowany, patrz *Znane problemy*.

## Dlaczego wersja natywna

| | Wersja Pythonowa (1.x) | **Wersja natywna (2.x)** |
|---|---|---|
| Pamięć, watcher | ok. 15 MB prywatnej (30 MB working set) | **poniżej 1 MB** |
| Pamięć, jeden mostek (Winamp) | ok. 28 MB prywatnej (60 MB working set) | **ok. 12 MB** |
| Razem z działającym Winampem | ok. 43 MB prywatnej (ok. 90 MB working set) | **ok. 13 MB** |
| Plik | 26,7 MB, samorozpakowująca się paczka PyInstallera | **jeden natywny exe, ok. 0,6 MB (590 KB)** |
| Start | za każdym razem rozpakowuje się do folderu tymczasowego | **startuje od razu**, nic się nie rozpakowuje |
| Antywirus | spakowane programy Pythona bywają oznaczane | zwykły kod natywny, **bez pakera** |
| Zależności | środowisko Pythona i ok. dziesięć pakietów w środku | **żadnych**: statyczne środowisko C, tylko własne komponenty Windows |
| Tagi i okładki | `mutagen` | własne właściwości muzyczne i miniatury Windows: **bez biblioteki tagów** |
| Sprawdzanie aktualizacji | wymaga `curl.exe` | wbudowane (WinHTTP) |

*Pamięć zmierzono na komputerze autora w Menedżerze zadań (wersja natywna, build deweloperski: build wydaniowy nie jest większy) i narzędziem `tools/measure.py` (Python 1.2.0).*

Do tego: dokładne przewijanie w Winampie i WACUP, czytnik Windows Media Playera z ściśle ograniczonymi skanami interfejsu, wyrażenia regularne w `config.json` **zgodne z wersją Pythonową**, przetestowany rdzeń (selektor utworu, wzorce tytułów, tabela odtwarzaczy i czytnik JSON mają testy jednostkowe uruchamiane przy każdym pushu) oraz ten sam folder danych i ustawienia co w 1.x, więc po aktualizacji konfiguracja zostaje.

## Funkcje

- Tytuł, wykonawca, album, **okładka** (wbudowana albo `cover.jpg` / `folder.jpg` obok pliku), **działający pasek postępu**
- Sterowanie z panelu multimediów Windows, ekranu blokady, klawiszy multimedialnych i zdalnych aplikacji: play/pauza, następny/poprzedni i **przewijanie** (dokładne w Winampie / WACUP, kliknięcie w pasek w WMP)
- **Każdy odtwarzacz jest osobnym źródłem** z własną nazwą (*Windows Media Player*, *Winamp*, …) ustawianą przez skrót w menu Start, dzięki czemu Windows 11 pokazuje ją zamiast *„Nieznana aplikacja"*
- Kilka odtwarzaczy naraz, każdy z własną sesją
- Startuje i kończy się razem z odtwarzaczem; działa cicho w tle (bez okna, bez uprawnień administratora)
- Instalacja, naprawa i odinstalowanie dwukrotnym kliknięciem exe; wpis w **Ustawienia → Aplikacje**, gdzie *Odinstaluj* pyta o potwierdzenie i może usunąć też exe, logi i ustawienia
- **Sprawdzanie aktualizacji** w najnowszym wydaniu na GitHubie (tylko powiadomienie, nic nie instaluje się samo; można wyłączyć)
- Okna dialogowe po polsku lub angielsku (zależnie od języka Windows)
- Własne odtwarzacze przez `config.json`, bez zmian w kodzie

## Obsługiwane odtwarzacze

| Odtwarzacz | Jak jest odczytywany | Pozycja / przewijanie | Stan |
|---|---|---|---|
| **Winamp** 2.x / 5.x | API komunikatów Winampa | dokładna pozycja, dokładne przewijanie | przetestowany z 2.9x |
| **WACUP** | to samo API komunikatów co Winamp | dokładna pozycja, dokładne przewijanie | ten sam kod co Winamp, opinie mile widziane |
| **Windows Media Player** (starszy) | UI Automation + otwarte pliki | prawdziwa pozycja, przybliżone przewijanie (klik w pasek) | nowość w 2.0, w trakcie weryfikacji |
| **foobar2000**, **MusicBee**, **XMPlay** | tytuł okna + otwarte pliki, play / pauza z sesji audio Windows, przyciski przez wiersz poleceń / polecenia multimedialne | pozycja szacowana, **bez przewijania** | eksperymentalne: formaty tytułów bywają różne |
| własny odtwarzacz | ten sam tryb generyczny, zdefiniowany w `config.json` | jak wyżej | patrz *Konfiguracja* |

Niektóre wersje (albo wtyczki) foobar2000, MusicBee i AIMP same publikują SMTC; tryb generyczny jest dla tych, które tego nie potrafią. Tryb generyczny nie może zapytać odtwarzacza, co robi, więc pracuje na tytule okna; jeśli tytuł Twojego odtwarzacza wygląda inaczej niż w ustawieniu wbudowanym, uruchom `wmp-smtc-bridge.exe --status` (wypisuje widziane tytuły okien) i popraw `title_regex`.

## Instalacja

1. Pobierz `wmp-smtc-bridge.exe` z [najnowszego wydania](https://github.com/dsg-arch-pl/wmp-smtc-bridge/releases) (jeśli chcesz, sprawdź go z `SHA256SUMS.txt`).
2. Połóż go tam, gdzie może zostać (np. `%LOCALAPPDATA%\Programs\wmp-smtc-bridge\`) i **kliknij dwukrotnie**. Dodaje się sam do autostartu, do *Ustawienia → Aplikacje* i tworzy skróty źródeł w menu Start. Nic więcej nie trzeba instalować.
3. Uruchom odtwarzacz i włącz coś. Otwórz panel multimediów (kliknij ikony głośności / sieci albo naciśnij klawisz multimedialny).

Ponowne dwukrotne kliknięcie pozwala **odinstalować** albo **naprawić** instalację (np. po przeniesieniu pliku).

**Aktualizacja z wersji Pythonowej (1.x).** Nic nie zamykaj ręcznie: kliknij dwukrotnie nowy exe (w dowolnym folderze) i wybierz *Nie* (naprawa). Nowy program zatrzymuje stary watcher i mostki (kończy procesy o tej samej nazwie pliku), przejmuje wpis autostartu, wpis w Aplikacjach i skróty oraz czyta Twój dotychczasowy `config.json`. Potem możesz skasować stary exe.

**Aktualizacje.** Około minuty po starcie, a potem raz dziennie, program pyta GitHuba o najnowsze wydanie (zwykłe zapytanie do `api.github.com`, nic o Tobie ani o komputerze nie jest wysyłane) i pokazuje powiadomienie, gdy jest nowsza wersja. Nigdy niczego sam nie pobiera ani nie instaluje: *Tak* otwiera stronę wydania. Ręcznie: `--check-update`, wyłączenie: `"check_updates": false` w `config.json`. Wersje przedpremierowe (np. beta) nie są ogłaszane.

**Windows SmartScreen / antywirus.** Exe nie jest podpisany certyfikatem, więc przy pierwszym uruchomieniu SmartScreen może ostrzec (*Więcej informacji → Uruchom mimo to*). Kod źródłowy jest w tym repozytorium, a exe z wydania buduje GitHub Actions; porównaj SHA-256 z `SHA256SUMS.txt`.

### Wiersz poleceń

| Argument | Co robi |
|---|---|
| *(brak)* | Instaluje albo — gdy już zainstalowany — odinstalowuje / naprawia |
| `--install` | Dodaje do autostartu i do *Ustawienia → Aplikacje*, od razu uruchamia watchera |
| `--uninstall` | Usuwa autostart, wpis w Aplikacjach i skróty, zatrzymuje procesy (bez pytań) |
| `--uninstall --confirm` | To samo z oknami potwierdzenia (to uruchamia *Ustawienia → Aplikacje*) |
| `--watch` | Uruchamia watchera (używany przez autostart) |
| `--bridge <id>` | Uruchamia mostek jednego odtwarzacza: `wmp`, `winamp`, `wacup`, `foobar2000`, `musicbee`, `xmplay`, … (startowany przez watchera) |
| `--launch <id> [ścieżka]` | Otwiera odtwarzacz (cel skrótów w menu Start) |
| `--check-update` | Sprawdza teraz, czy jest nowsze wydanie, i pokazuje wynik |
| `--status` | Zapisuje `status.txt` (odtwarzacze, skróty, tytuły okien, otwarte pliki audio, ostatnie linie logów) i otwiera go; dołącz go do zgłoszeń błędów |
| `--open-config` | Tworzy `config.json` z szablonu, jeśli go brak, i otwiera w Notatniku |
| `--dump-ui` | Zapisuje drzewo UI WMP do `uia_dump.txt` (patrz *Inne języki i widoki WMP*) |
| `--self-test` | Sprawdza build |
| `--version`, `--help` | Wypisuje wersję / listę |

Exe nie ma własnego okna konsoli; `--version`, `--help` i `--self-test` wypisują do konsoli, z której zostały uruchomione. Logi i ustawienia leżą w `%LOCALAPPDATA%\wmp-smtc-bridge\` (`bridge.log` dla WMP, `bridge-<odtwarzacz>.log` dla pozostałych, `watcher.log`, `update.log`, `config.json`).

## Jak to działa

[![Jak to działa](docs/diagram.pl.png)](docs/diagram.pl.png)

1. **Watcher** czeka na obsługiwane odtwarzacze i uruchamia lub zatrzymuje **osobny proces mostka dla każdego odtwarzacza** (bez okna). Procesy muszą być osobne, bo nazwa źródła multimediów należy do procesu.
2. **Windows Media Player:** wątek w tle czyta okno WMP przez **UI Automation** (suwak przewijania, przyciski transportu, tekst „aktualnie odtwarzane"). WMP nie mówi, który plik gra, więc pliki audio otwarte przez `wmplayer.exe` są tylko *kandydatami*, a o wyborze decyduje tekst z okna. W widoku *Aktualnie odtwarzane*, który nie ma takiego pola, używany jest krótki, ograniczony skan tekstów okna.
3. **Winamp / WACUP:** mostek rozmawia z oknem odtwarzacza przez udokumentowane API komunikatów Winampa (`wa_ipc.h`): stan, dokładna pozycja i długość, bieżący wpis playlisty (odczytywany z pamięci odtwarzacza przez `ReadProcessMemory`) oraz `IPC_JUMPTOTIME` do dokładnego przewijania. Bez UI Automation i bez klikania myszą.
4. **Inne odtwarzacze:** mostek czyta tytuł głównego okna wyrażeniem regularnym, szuka pliku audio wśród plików otwartych przez proces (ten sam selektor co dla WMP) i szacuje pozycję. Przyciski idą przez wiersz poleceń odtwarzacza albo `WM_APPCOMMAND`.
5. Tagi, długość i okładka pochodzą od samego Windows (właściwości muzyczne i miniatura pliku).
6. Dane są publikowane przez sesję SMTC obiektu `MediaPlayer` pod własnym AppUserModelID. Nazwę pokazywaną w Windows 11 system bierze ze **skrótu w menu Start** z tym identyfikatorem (nazwa jest też zapisywana w rejestrze dla aplikacji, które ją czytają).
7. Play / pauza jest czytana z kontrolek odtwarzacza, a gdy się ich nie da odczytać, z **sesji audio**, którą Windows prowadzi dla odtwarzacza (aktywna sesja oznacza, że gra dźwięk).
8. Polecenia z SMTC wracają do odtwarzacza: `WM_APPCOMMAND` (WMP, generyczne) albo `WM_COMMAND` / IPC (Winamp). Gdy długość utworu jest nieznana, nie jest publikowany żaden pasek postępu zamiast wprowadzającego w błąd.

## Konfiguracja

`--open-config` tworzy i otwiera `config.json`. Wszystkie klucze są opcjonalne:

```json
{
  "language": "auto",
  "check_updates": true,
  "update_interval_hours": 24,
  "players": ["wmp", "winamp", "wacup", "foobar2000", "musicbee", "xmplay"],
  "source_names": { "winamp": "Winamp" },
  "start_menu_shortcuts": true,
  "no_track_title": "Brak utworu",
  "custom_players": {}
}
```

| Klucz | Znaczenie |
|---|---|
| `language` | Język okien: `auto` (język Windows), `en` albo `pl` |
| `check_updates`, `update_interval_hours` | Sprawdzanie aktualizacji włączone / wyłączone i jak często (godziny) |
| `players` | Jakich odtwarzaczy pilnuje watcher |
| `source_names` | Nazwa źródła multimediów dla każdego odtwarzacza |
| `start_menu_shortcuts` | `false` = nie twórz skrótów w menu Start (panel Windows 11 może wtedy pokazać *Nieznana aplikacja*) |
| `no_track_title` | Tytuł pokazywany, gdy utwór nie jest rozpoznany |
| `custom_players` | Własne odtwarzacze albo zmiany ustawień wbudowanych (niżej) |
| `seek_names`, `pos_names`, `pause_names`, `play_names` | Nazwy elementów UI w innych językach WMP (patrz niżej) |

### Dodawanie odtwarzacza i poprawianie ustawień wbudowanych

`custom_players` dodaje odtwarzacz działający jak foobar2000 i inne generyczne albo nadpisuje pojedyncze klucze ustawienia wbudowanego (reszta zostaje):

```json
"custom_players": {
  "aimp": {
    "exe": "AIMP.exe",
    "name": "AIMP",
    "title_regex": "^(?P<text>.+?)(?: - AIMP)?$",
    "paused_regex": "(?i)\\bpaused\\b"
  },
  "foobar2000": { "paused_regex": "\\[paused\\]" }
}
```

`title_regex` jest dopasowywany do tytułu okna i musi mieć grupę `text` (co gra; albo grupy `artist` i `title`); tytuł, który nie pasuje, oznacza *zatrzymano*. `paused_regex` jest szukany w tytule; bez niego widoczny tytuł oznacza *gra*. Opcjonalnie: `window_class`, `cli` (argument wiersza poleceń dla przycisku, np. `{"next": "/next"}`). Składnia jest taka sama jak w wersji Pythonowej (`(?P<nazwa>…)`, początkowe `(?i)`), tłumaczona wewnętrznie.

## Inne języki i widoki WMP

Nazwy elementów interfejsu **zależą od języka**. Domyślnie są polskie (`Szukaj`, `Pozycja bieżąca`, `Wstrzymaj`, `Odtwórz`) oraz zgadnięte angielskie (`Seek`, `Current position`, `Pause`, `Play`), które **nie zostały zweryfikowane**. Aby dostosować mostek:

1. Uruchom WMP i odtwórz coś.
2. Uruchom `wmp-smtc-bridge.exe --dump-ui`. Zapisuje `uia_dump.txt` w folderze danych i otwiera go.
3. Znajdź `Slider` do przewijania, `Edit` z aktualnym czasem i przyciski w grupie `TransportButtongroup`.
4. Wpisz te nazwy do `config.json` jako `seek_names`, `pos_names`, `pause_names` (przycisk widoczny podczas grania) i `play_names` (widoczny przy pauzie).

Ten sam zrzut jest najlepszym zgłoszeniem błędu, gdy mostek nie reaguje w jakimś widoku lub skórce WMP: uruchom WMP w tym widoku, wykonaj `--dump-ui` i dołącz `uia_dump.txt` do zgłoszenia.

## Rozwiązywanie problemów

- **„Nieznana aplikacja" w panelu multimediów Windows 11:** nazwa pochodzi ze skrótu w menu Start w folderze *WMP-SMTC Bridge*. Sprawdź, czy skrót istnieje (dwukrotne kliknięcie exe → *napraw* tworzy go ponownie), potem zamknij i otwórz odtwarzacz. Windows może potrzebować minuty albo ponownego zalogowania, żeby zauważyć nowy skrót.
- **Odtwarzacz nie jest obsługiwany przez watchera:** wykonaj `--status`. Pokazuje, czy odtwarzacz jest widziany jako uruchomiony, jakie pliki audio ma otwarte i ostatnie linie logów.
- **WMP: brak postępu, zły stan odtwarzania albo zły utwór:** zobacz linie `WMP UI: …` w `bridge.log` (mówią, które kontrolki zostały znalezione i dlaczego któraś zniknęła). WMP chowa lub przebudowuje dolny pasek (suwak i przyciski) w niektórych widokach i po zminimalizowaniu okna; wtedy przewijanie jest niedostępne, dopóki pasek nie wróci, ale stan play / pauza nadal działa, bo jest też czytany z sesji audio Windows. Jeśli kontrolka ma *NO*, choć jest widoczna, Twój WMP używa innych nazw w interfejsie: patrz *Inne języki i widoki WMP*.
- **foobar2000 / MusicBee / XMPlay / własny odtwarzacz nie pokazuje utworu, okładki albo zły stan:** wykonaj `--status` i zobacz linie *window title seen* oraz *open audio files*. Popraw `title_regex` / `paused_regex` (patrz wyżej). Play / pauza jest brana z sesji audio odtwarzacza w Windows (oraz z tytułu, jeśli wzorzec zna `paused`). Bez rozpoznanego pliku nie ma okładki ani paska postępu.
- **Exe nie robi nic widocznego:** to normalne, działa w tle. Zajrzyj do `status.txt` (`--status`) i do logów.

## Znane problemy

- **2.0.0-beta.1:** Winamp i WACUP to przetestowane ścieżki. Windows Media Player i odtwarzacze generyczne powstały na podstawie zachowania i dokumentacji odtwarzaczy i są weryfikowane na prawdziwych instalacjach; zgłaszaj, co widzisz, razem z wynikiem `--status`.
- **foobar2000, MusicBee, XMPlay** są obsługiwane trybem generycznym: pozycja szacowana, bez przewijania, a okładka tylko wtedy, gdy da się rozpoznać grający plik. Stare wersje (np. foobar2000 0.8) pokazują zwykły tytuł, nowsze mogą same publikować SMTC.
- **Nazwa źródła:** inne aplikacje pokazują źródło po swojemu: część czyta surowy identyfikator (`WindowsMediaPlayer`, `Winamp`), inne skróconą nazwę. Panel Windows 11 używa nazwy skrótu; jeśli nadal pisze *Nieznana aplikacja*, zgłoś to w Issues z numerem kompilacji Windows.
- **Winamp** jest obsługiwany tylko przez API komunikatów; nie ma przycisków w miniaturze na pasku zadań ani wtyczki do Winampa.

## Ograniczenia

- Tylko lokalne pliki audio (bez płyt CD i wideo). Strumienie w Winampie pokazują tytuł wyświetlany przez Winampa, bez okładki.
- Rozpoznawanie utworu w WMP opiera się na tekście „aktualnie odtwarzane"; utwory o jednakowych tytułach mogą być niejednoznaczne.
- Przewijanie w WMP jest przybliżone (około sekundy), bo to kliknięcie w pasek o szerokości 700–800 px.
- Obsługa WMP zależy od drzewa UI Automation; inna wersja WMP lub skórka może je zmienić.

## Podobne projekty

To nie jedyny sposób na wprowadzenie starego odtwarzacza do kontrolek multimediów Windows. Zależnie od tego, czego używasz, któryś z poniższych może pasować lepiej:

| Projekt | Co robi |
|---|---|
| [T0biasCZe/Windows-Media-Player-Discord-RPC](https://github.com/T0biasCZe/Windows-Media-Player-Discord-RPC) | Discord Rich Presence dla Windows Media Playera; nowsze wersje przekazują dane i sterowanie także do SMTC |
| [laszlolukacs/gen_smtcinterop](https://www.github.com/laszlolukacs/gen_smtcinterop) | wtyczka do Winampa (DLL, Winamp 5.9.1) udostępniająca SMTC; instalowana wewnątrz Winampa |
| wtyczki dla AIMP, foobar2000 (`foo_mediacontrol`) i MusicBee (`mb_MediaControl`) | obsługa SMTC dla tych odtwarzaczy, wymienione w [dokumentacji Music Presence](https://docs.musicpresence.app/setup/media-player/) |
| [jayfunc/WindowsMediaController](https://github.com/jayfunc/WindowsMediaController) | biblioteka do odczytu i sterowania sesjami SMTC (przydatna do testów) |

Czym ten projekt się różni: działa **z zewnątrz** (bez wtyczki instalowanej w odtwarzaczu), obsługuje kilka odtwarzaczy jednym małym programem w tle i nadaje każdemu własną nazwę źródła w Windows 11. Znasz inny podobny projekt? Napisz w [Issues](https://github.com/dsg-arch-pl/wmp-smtc-bridge/issues), dopiszę.

## Własny build

Potrzebujesz Visual Studio 2022 (obciążenie *Programowanie aplikacji klasycznych w C++*) i CMake (jest w tym obciążeniu).

```bat
native\build.bat
```

albo otwórz folder `native` w Visual Studio (*Plik → Otwórz → Folder*) i zbuduj konfigurację **Release** (wybierz `x64-Release` na liście u góry: domyślnie jest Debug, który daje dużo większy exe). Wynik to `native\build\Release\wmp-smtc-bridge.exe` (statyczne środowisko C: nic więcej do kopiowania). Build deweloperski ma przyrostek `-native` w folderze danych, mutexach i skrótach, żeby mógł stać obok zainstalowanego wydania; `-DWMPB_FINAL=ON` go usuwa (robi to workflow wydania).

`ctest --test-dir native\build -C Release` uruchamia testy jednostkowe rdzenia niezależnego od platformy; budują się i przechodzą także na Linuksie (`cmake -S native -B build && cmake --build build && ctest --test-dir build`). `python tools/measure.py` otwiera małe okno z rozmiarem exe i pamięcią działających procesów. Więcej w [`native/README.md`](native/README.md) i [`RELEASING.md`](RELEASING.md).

```
native/          program (C++20, C++/WinRT, API Windows)
legacy-python/   wersja Pythonowa 1.x (dla porównania i dla linii 1.x)
docs/            grafiki; tools/ je odtwarza (make_icon, make_overview, make_diagram)
assets/          ikona
```

## Współtworzenie

Zgłoszenia błędów i pull requesty są mile widziane w [Issues](https://github.com/dsg-arch-pl/wmp-smtc-bridge/issues). Szczególnie przydatne są zweryfikowane nazwy elementów UI dla innych języków WMP i działające wzorce tytułów dla innych odtwarzaczy.

## Autorzy

Autor: [@dsg-arch-pl](https://github.com/dsg-arch-pl), zbudowane wspólnie z [Claude](https://claude.ai) od Anthropic.

## Licencja

[MIT](LICENSE)
