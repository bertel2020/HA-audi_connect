# Änderungsprotokoll

*[🇬🇧 English version](CHANGELOG.en.md)*

`ha_audi_connect` beginnt bei 1.0.0. Die Versionen 2.x der früheren Integration `audiconnect` stehen auf der [Release-Seite des Upstreams](https://github.com/audiconnect/audi_connect_ha/releases).

## 1.2.0 – 2026-12-01

**Neu**
- **Ladeprofile:** Ein neues Ladeprofil mit Ladeziel bekommt beim nächsten Abruf seine Entität. Ein Neuladen der Integration ist nicht mehr nötig.
- **Fahrzeugliste:** Sie wird einmal täglich neu gelesen. Kommt ein Auto im Konto hinzu oder fällt eines weg, lädt der Eintrag neu und legt die Entitäten an, statt dass dafür ein manuelles Neuladen nötig ist.

**Geändert**
- **Mindestversion:** Home Assistant 2025.11.0 oder neuer. Frühere Versionen kennen `async_update_and_abort` nicht, Neuanmeldung und Neukonfiguration brachen dort mit einem Fehler ab.
- **Diagnosedienste:** `probe_api`, `probe_api_paths` und `test_climatisation_write` darf nur noch ein Administrator aufrufen. `probe_api` lehnt Pfade mit geschweiften Klammern (außer `{vin}` auf `bff/`-Pfaden) und Jobs mit Sonderzeichen ab.
- **S-PIN:** Das Feld ist maskiert und muss aus vier Ziffern bestehen (oder leer sein). Der Vorheizer meldet eine fehlende S-PIN gleich, statt `spin: null` zu senden.
- **Timer:** Die Uhrzeit muss `HH:MM` entsprechen und wird schon beim Dienstaufruf geprüft.
- **Abhängigkeiten:** `beautifulsoup4` entfällt. Home Assistant bindet eine ältere Version fest, die Anforderung `>=4.15.0` ließ sich daneben nicht installieren.
- **Befehle:** Die Aktualisierung nach einem Befehl läuft im Hintergrund und blockiert nicht mehr die Befehle dahinter.
- **Laden und Klima:** Der Befehl kehrt zurück, sobald Audi ihn angenommen hat. Die Bestätigung durch das Auto (bis zu 15 s beim Laden, bis zu 80 s beim Klima) läuft im Hintergrund. Lehnt das Auto den Befehl danach ab, steht das als Warnung im Log, und die Entitäten lesen den Zustand neu. Bisher meldete der Aufruf diesen Fehler selbst.
- **HTTP 429:** Nennt Audi mit `Retry-After` eine Wartezeit, ruft die Integration bis dahin nicht mehr ab. Der nächste planmäßige Abruf liegt frühestens danach, ein Abruf in der Pause (Taste, Befehl) behält die alten Werte, statt eine weitere 429 zu holen. Die Wartezeit ist auf eine Stunde begrenzt.
- **Standort:** Das Attribut `position_age_minutes` des Geräte-Trackers entfällt. Es änderte sich bei jeder Abfrage und füllte die Datenbank ohne neuen Messwert. `position_freshness` bleibt.
- **Dienst `start_climate_control`:** `climatisation_mode` akzeptiert nur `comfort` oder `economy`.
- **Dienst-Symbole:** Die Dienste der Integration haben Symbole.
- **Start:** Beim Einrichten gibt es nur einen Anmeldeversuch. Ist Audi nicht erreichbar, wiederholt Home Assistant das Einrichten selbst, statt dass der Start mindestens 30 Sekunden hängt.

**Behoben**
- **Aktualisieren-Taste:** Sie meldete auch dann Erfolg, wenn die Aktualisierung fehlschlug.
- **Geräte-Aufräumen:** Das Gerät eines Autos wird erst entfernt, wenn es in drei Abfragen nacheinander fehlte. Eine einzelne unvollständige Antwort löscht so keine Namen und Bereiche mehr.
- **Dauernde Neuanmeldung:** Ein fehlgeschlagener Teilabruf (etwa HTTP 429 oder 5xx) löste bei jeder Abfrage eine vollständige Anmeldung samt Wechsel des Refresh-Tokens aus. Neu angemeldet wird nur noch bei 401 oder Verbindungsabbruch.
- **Entitäten bei Ausfall:** Lieferte kein Auto einen Statusbericht, galt die Abfrage trotzdem als erfolgreich, und die Entitäten blieben mit alten Werten „verfügbar“. Jetzt schlägt die Abfrage fehl.
- **Befehle:** Eine Annahme mit 201 oder 204 (Timer, Ladeprogramm, Hupen und Blinken, Klima- und Ladeeinstellungen) wurde als Fehlschlag gemeldet.
- **FIN im Log:** Fehlertexte von Anfragen enthielten die volle FIN in der URL und standen unmaskiert im Log, im Traceback und in der Fehlermeldung der Abfrage. Alles läuft jetzt durch die Maskierung, der Traceback steht auf Debug-Ebene.
- **Neuanmeldung (Reauth):** Lieferte das Auth0-Token nur eine Kennung statt der E-Mail-Adresse, brach sie mit „falsches Konto“ ab.
- **Schalter und Temperatur:** Ein angenommener, aber vom Auto nie umgesetzter Schalterzustand blieb bis zum Neustart stehen, jetzt verfällt er nach 20 Minuten. Eine fehlgeschlagene Solltemperatur wird zurückgenommen.
- **Schloss:** Das Ergebnis wird nach der Aktualisierung gelesen, nicht davor. Zwei Befehle kurz nacheinander meldeten sonst fälschlich „nicht bestätigt“.
- **Parallele Anfragen:** Abfrage und Befehle teilten sich Token und Client-ID, eine Anmeldung konnte sie mitten in einer Anfrage zurücksetzen. Das Token wird jetzt mit jeder Anfrage übergeben.
- **Fahrten:** Ein Auto ohne Fahrten erzeugte bei jeder Abfrage einen Fehler.
- **Migration:** Ein Eintrag aus einer neueren Version (nach einem Downgrade) wird abgelehnt statt mit unbekanntem Aufbau geladen.
- **Anmeldung:** Eine Antwort ohne Zugriffstoken wird als Fehler gemeldet, statt später mit einem `KeyError` zu scheitern.

## 1.1.0 – 2026-11-27

**Neu**
- **Karte – Warnmeldungen:** Ein Tipp auf den Chip „Warnung" oder auf die Zeile im Bereich Fahrzeug öffnet einen Dialog mit den Meldungen des Autos, samt Symbol. Das Warnzeichen mit der Zahl steht auch im Kopf des eingeklappten Bereichs Fahrzeug.
- **Sprache des Autos:** Die Texte, die das Auto selbst meldet (etwa die Warnmeldungen), kommen in der Sprache des Marktes deines Kontos, nicht mehr auf Englisch.

**Geändert**
- **Warnmeldungen:** Der Sensor heißt „Warnmeldungen", der Binärsensor „Warnmeldung aktiv" (englisch „Warning messages", „Warning message active"). Neue Installationen bekommen daraus die Entity-IDs `…_warning_messages` und `…_warning_message_active`. Bestehende Entitäten behalten ihre ID.
- **Symbole der Meldungen:** Sie stehen nicht mehr in den Attributen des Sensors, sondern werden einmal gemerkt und der Karte auf Anfrage geliefert. Das hält die Datenbank klein. Ein Symbol erscheint erst, nachdem die Meldung einmal gemeldet wurde.

## 1.0.0 – 2026-11-22

**Neu**
- **Karte:** Die Integration bringt eine eigene Dashboard-Karte (`audi-connect-card`) mit: Foto oder Symbol, Status, Ladeband, Fahrten, Fahrzeugdetails und eine einklappbare Klimatisierung. Ein Tipp auf den Titel öffnet die Integration, langes Drücken aktualisiert die Fahrzeugdaten.
- **Karte – Türen und Fenster:** Eine realistische Draufsicht auf das Auto im Dialog, mit einem Statussymbol je Tür und Fenster.
- **Karte – Editor:** Audi-Logo, Fahrten, Klimatisierung und Fahrzeugdetails lassen sich ein- und ausschalten. Die Sitz- und Zonentasten vorne und hinten sind getrennte Optionen (standardmäßig aus). „Letzte Fahrt“ und „Langzeit“ sind einzeln wählbar (`show_trip_last`, `show_trip_long`), und die Zeilen der Fahrzeugdetails lassen sich auswählen (`stats_rows`); angeboten wird nur, was das Auto meldet.
- **Karte – Anzeige:** Fehlgeschlagene Aktionen, der Tag des Ladeendes, Bedienung per Tastatur und Screenreader und ein unbekannter Schlosszustand statt „verriegelt“. Die letzte Fahrt zeigt, wann sie endete („vor 10 Std.“).
- **Fahrten:** Sensoren für die letzte Fahrt und die Langzeit-Summen, mit Zustandsklassen, damit die Summen Langzeitstatistiken behalten. Dazu der Zeitstempel-Sensor „Letzte Fahrt Ende“, der nur einen Wert liefert, wenn das Auto eine echte Zeit mit Zeitzone schickt.
- **Weitere Sensoren:** Öffnung der Fenster in Prozent, Warnmeldungen, Parkbremse, Batteriepflege-Modus, Klimatisierungsmodus (auch als Auswahl), Ladeszenario, Sicherheitsstatus des Autos und das Ende der Online-Dienste.
- **Laden:** Die vom Auto gemeldeten Ladeziel-Grenzen, eine Auswahl für den Ladestrom des Profils, in dem das Auto steht, und der Schalter zum automatischen Entriegeln des Ladesteckers (experimentell). Langzeitstatistiken für Ladestand, Reichweite, Tankfüllung, Ladeleistung und Außentemperatur.
- **Bedienung:** Hupen-Taste (standardmäßig aus, getrennt vom stillen Blinken). Dienste zum Anlegen, Löschen und Ein-/Ausschalten von Klimatisierungs-Timern.
- **Übersetzungen:** Entitätsnamen auf Englisch und Deutsch, dazu vollständige Übersetzungen für fi, fr, nl, nb, pt und pt-BR. Entitäts-IDs entstehen aus den englischen Namen, in welcher Sprache Home Assistant auch läuft.
- **Fehlersuche:** Zwei Optionen, beide standardmäßig aus: Die Rohantworten des Autos ins Debug-Log schreiben (FIN, Positionen, Benutzer-ID, PINs und Tokens maskiert) und optional FIN und Position ungeschwärzt lassen. Anmelde- und Token-Routen werden nie geloggt.
- **Reparatur-Hinweise:** Meldet das Auto Online-Dienste als beendet oder endet einer innerhalb von 30 Tagen, erscheint unter **Reparaturen** ein Hinweis mit den Diensten und dem Datum. Er verschwindet von selbst.
- **Fehlermeldungen:** Die Meldungen bei fehlgeschlagenen Befehlen, Dienstaufrufen und der Anmeldung sind übersetzt (8 Sprachen).
- **Diagnose:** Sie listet alle Capability-IDs und die Supports-Flags des Autos, benennt die Routen für Klimatisierung, Laden, Aufwecken, Hupen und Timer und sagt, welche Fahrtwerte vorliegen. `probe_api` und lesende Proben bekannter Routen (BFF, GraphQL, `bs/`, Fahrten).

**Geändert**
- **Domain:** Die Integration heißt jetzt `ha_audi_connect` (vorher `audiconnect`), und das Verzeichnis `custom_components/ha_audi_connect`, damit sie sich nicht mit der Upstream-Integration überschneidet. Das ist eine neue Integration für Home Assistant: Eintrag entfernen, neu einrichten, Dienste `audiconnect.*` in Automationen auf `ha_audi_connect.*` umstellen. Verlauf und Entity-IDs bleiben erhalten, wenn der alte Eintrag vorher entfernt wird (siehe README).
- **Laden starten und stoppen:** Die Tasten bleiben, sind aber experimentell und standardmäßig deaktiviert: Audi nimmt den Befehl an, ein A6 e-tron führt ihn nicht aus.
- **Standlicht und Bremsstatus:** Beide zeigen schlicht An/Aus statt „Sicher/Unsicher“.
- **Aufwecken:** Die Taste ist standardmäßig aus. Ein Aufwecken, das das Auto nicht ausführt, ist eine Warnung und kein Fehler.
- **Optionen:** Das Abfrageintervall wird erklärt. Entitäten sind nach Nutzung einsortiert, Verbindungsdetails in der Diagnose, der Kilometerstand in der Hauptansicht. Der Fahrzeugtyp gehört zum Gerätemodell und ist kein Sensor mehr.
- **Sensoren nur bei Bedarf:** Konnektivität, Aktivität, AC-Strombegrenzung und ein weiterer Motor entstehen nur bei Autos, die sie melden. Die Händler- und Service-Sensoren erscheinen nur, wenn es etwas zu zeigen gibt.
- **Befehle:** Befehle ans Auto (Schalter, Tasten, Schloss, Klima, Zahlen, Auswahlen) laufen nacheinander statt gleichzeitig, weil Audi die Anfragen begrenzt.
- **Neuanmeldung:** Sie lehnt ein anderes myAudi-Konto ab als das, mit dem der Eintrag eingerichtet wurde.

**Korrigiert**
- **Diagnose:** Ein Fahrtende, das als echte Zeit ankommt, gilt als lesbar.
- **Anmeldung:** Ein rotierter Refresh-Token bleibt erhalten, wenn ein späterer Login- oder Aktualisierungsschritt scheitert. Nach einem Befehl, der schon aktualisiert hat, folgt keine zweite Cloud-Abfrage.
- **Eingaben:** Zahlen und Auswahlen zeigen den eben geschriebenen Wert, bis das Auto einen anderen meldet. Die Zieltemperatur eines stehenden Autos wird in 0,5-Grad-Schritten ins Auto geschrieben.
- **Werte:** Die Restladezeit ist unbekannt statt 0, solange ohne Schätzung geladen wird. Abfahrtstimer und Ladeziel-Grenzen werden so gelesen, wie der A6 sie meldet. Der Device-Tracker speichert die FIN nicht mehr als Attribut. Geheimnisse werden in Logs geschwärzt.
- **Karte:** Glas und Tagfahrlicht behalten ihre Farbe, unabhängig von der Primärfarbe des Themes. Der Fokus bleibt im geöffneten Dialog.

**Entfernt**
- Der Sensor für das Navigationsziel des Ladens, der doppelte Sensor für den Ziel-Ladestand und die lokalen Händler- und Servicedaten.
- Die Option „Cloud-Aktualisierung beim Start“: Wurde die erste Abfrage übersprungen, gab es keine Entitäten.
- Die ungenutzte alte Lader-Abfrage und der nicht erreichbare Schritt für den Geräte-Code.
