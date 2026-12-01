# Changelog

*[🇩🇪 Deutsche Version](CHANGELOG.md)*

`ha_audi_connect` starts at 1.0.0. The versions 2.x of the former integration `audiconnect` are on the [upstream releases page](https://github.com/audiconnect/audi_connect_ha/releases).

## 1.2.0 – 2026-12-01

**New**
- **Charging profiles:** A new charging profile with a charge target gets its entity with the next poll. Reloading the integration is no longer needed.
- **Vehicle list:** It is read again once a day. When a car is added to or removed from the account, the entry reloads and creates the entities, so no manual reload is needed.

**Changed**
- **Minimum version:** Home Assistant 2025.11.0 or newer. Earlier versions do not have `async_update_and_abort`, so reauthentication and reconfiguration failed there with an error.
- **Diagnostic services:** `probe_api`, `probe_api_paths` and `test_climatisation_write` can only be called by an administrator. `probe_api` rejects paths with curly braces (other than `{vin}` on `bff/` paths) and jobs with special characters.
- **S-PIN:** The field is masked and must be four digits (or empty). The pre-heater reports a missing S-PIN straight away instead of sending `spin: null`.
- **Timers:** The time must be `HH:MM` and is checked when the service is called.
- **Dependencies:** `beautifulsoup4` is gone. Home Assistant pins an older version of it, so the requirement `>=4.15.0` could not be installed next to it.
- **Commands:** The refresh after a command runs in the background and no longer blocks the commands queued behind it.
- **Charging and climate:** The command returns once Audi has accepted it. The car's confirmation (up to 15 s for charging, up to 80 s for climate) runs in the background. If the car rejects the command afterwards, a warning is logged and the entities read the state again. Before, the call itself reported that error.
- **HTTP 429:** When Audi names a wait with `Retry-After`, the integration stops polling until then. The next scheduled poll is no earlier than that, and a poll inside the pause (button, command) keeps the old values instead of drawing another 429. The wait is capped at one hour.
- **Position:** The device tracker's `position_age_minutes` attribute is gone. It changed on every poll and filled the database without a new measurement. `position_freshness` stays.
- **Service `start_climate_control`:** `climatisation_mode` accepts only `comfort` or `economy`.
- **Service icons:** The integration's services have icons.
- **Startup:** Setup makes a single login attempt. If Audi is unreachable, Home Assistant retries the setup itself instead of the start hanging for at least 30 seconds.

**Fixed**
- **Refresh button:** It reported success even when the refresh failed.
- **Device cleanup:** A car's device is removed only once it was missing from three polls in a row, so a single incomplete answer no longer drops names and areas.
- **Constant re-login:** A failed partial request (HTTP 429 or 5xx, say) triggered a full login with a new refresh token on every poll. It now logs in again only on a 401 or a lost connection.
- **Entities during an outage:** When no car delivered a status report, the poll still counted as successful and the entities stayed "available" with old values. The poll now fails.
- **Commands:** An acceptance with 201 or 204 (timers, charge mode, honk and flash, climate and charging settings) was reported as a failure.
- **VIN in the log:** Error texts of requests contained the full VIN in the URL and reached the log, the traceback and the poll's error message unmasked. All of it now goes through the masking, and the traceback is at debug level.
- **Reauthentication:** When the Auth0 token carried only an identifier and no e-mail address, it aborted with "wrong account".
- **Switch and temperature:** A switch state the car accepted but never acted on stayed until a restart; it now expires after 20 minutes. A failed target temperature is rolled back.
- **Lock:** The result is read after the refresh, not before. Two commands in quick succession falsely reported "not confirmed".
- **Concurrent requests:** The poll and commands shared the token and client ID, and a login could reset them in the middle of a request. The token now travels with each request.
- **Trips:** A car with no trips raised an error on every poll.
- **Migration:** An entry from a newer version (after a downgrade) is refused instead of being loaded with an unknown layout.
- **Login:** A reply without an access token is reported as an error instead of failing later with a `KeyError`.

## 1.1.0 – 2026-11-27

**New**
- **Card – warning messages:** Tapping the "Warning" chip or the row in the Vehicle section opens a dialog with the car's messages and their symbols. The warning sign with the count also shows in the header of the collapsed Vehicle section.
- **The car's language:** The texts the car reports itself (the warning messages, for one) come in the language of your account's market, no longer in English.

**Changed**
- **Warning messages:** The sensor is called "Warning messages" and the binary sensor "Warning message active" (German: "Warnmeldungen", "Warnmeldung aktiv"). New installations get the entity IDs `…_warning_messages` and `…_warning_message_active` from them. Existing entities keep their IDs.
- **Symbols of the messages:** They are no longer in the sensor's attributes. They are kept once and handed to the card on request, which keeps the database small. A symbol only appears once its message has been reported.

## 1.0.0 – 2026-11-22

**New**
- **Card:** The integration ships its own dashboard card (`audi-connect-card`): photo or icon, status, charging band, trips, vehicle details and a fold-away climatisation panel. Tap the title to open the integration, hold it to refresh the vehicle data.
- **Card – doors and windows:** A realistic top view of the car in the dialog, with a status badge for each door and window.
- **Card – editor:** The Audi logo, trips, climate and vehicle details can be switched on and off. The front and rear seat and zone buttons are separate options (off by default). The last trip and the long-term trip can be chosen one by one (`show_trip_last`, `show_trip_long`), and the rows of the vehicle details can be selected (`stats_rows`); only what the car reports is offered.
- **Card – display:** Failed actions, the day a charge finishes, keyboard and screen-reader access, and an unknown lock state instead of "locked". The last trip says when it ended ("10 h ago").
- **Trips:** Sensors for the last trip and the long-term totals, with state classes so the totals keep long-term statistics. Plus the timestamp sensor "Last trip ended", which only gives a value when the car sends a real time with a time zone.
- **More sensors:** How far each window is open in percent, warning messages, parking brake, battery care mode, climatisation mode (also as a select), charging scenario, the car's security status and when the online services end.
- **Charging:** The charge target limits the car reports, a select for the charging current of the profile the car stands in, and the switch for the charging plug's auto-unlock (experimental). Long-term statistics for charge level, range, tank level, charging power and outdoor temperature.
- **Controls:** A horn button (off by default, apart from the silent flash). Services to create, delete and switch climatisation timers on or off.
- **Translations:** Entity names in English and German, plus complete fi, fr, nl, nb, pt and pt-BR translations. Entity IDs come from the English names, whatever language Home Assistant uses.
- **Troubleshooting:** Two options, both off by default: write the car's raw replies to the debug log (VIN, positions, user ID, PINs and tokens masked), and optionally leave the VIN and the position in. Sign-in and token routes are never logged.
- **Repair hints:** When the car reports online services as ended, or one ends within 30 days, a hint under **Repairs** names the services and the date. It goes away by itself.
- **Error messages:** The messages for failed commands, service calls and the sign-in are translated (8 languages).
- **Diagnostics:** They list every capability ID and the car's supports flags, name the climatisation, charging, wake-up, honk and timer routes, and say which trip figures are held. `probe_api` and read-only probes of known routes (BFF, GraphQL, `bs/`, trips).

**Changed**
- **Domain:** The integration is now called `ha_audi_connect` (it was `audiconnect`), in the directory `custom_components/ha_audi_connect`, so it no longer overlaps with the upstream integration. Home Assistant sees a new integration: remove the entry, set it up again, and change `audiconnect.*` services in automations to `ha_audi_connect.*`. History and entity IDs are kept when the old entry is removed first (see the README).
- **Start and stop charging:** The buttons stay, but are experimental and disabled by default: Audi accepts the command, an A6 e-tron does not carry it out.
- **Parking light and braking status:** Both show plain On/Off instead of "Safe/Unsafe".
- **Wake-up:** The button is off by default. A wake-up the car does not carry out is a warning, not an error.
- **Options:** The scan interval is explained. Entities are filed by use, with connection details in diagnostics and the odometer in the main view. The car type is part of the device model and no longer a sensor.
- **Sensors only when needed:** Connectivity, activity, the AC current limit and a further engine are only created for cars that report them. The dealer and service sensors only appear when there is something to show.
- **Commands:** Commands to the car (switches, buttons, lock, climate, numbers, selects) now run one after the other instead of at once, because Audi limits the requests.
- **Reauthentication:** It refuses a different myAudi account than the one the entry was set up with.

**Fixed**
- **Diagnostics:** A trip end that arrives as a real time counts as readable.
- **Sign-in:** A rotated refresh token is kept when a later login or refresh step fails. No second cloud poll follows a command that already refreshed.
- **Inputs:** Numbers and selects show the value just written until the car reports another one. The target temperature of a stopped car is written to the car in half-degree steps.
- **Values:** The remaining charge time is unknown, not 0, while charging without an estimate. Departure timers and the charge target limits are read the way the A6 reports them. The device tracker no longer stores the VIN as an attribute. Secrets are redacted in logs.
- **Card:** Glass and daytime running lights keep their colour whatever the theme's primary colour is. The focus stays inside the open dialog.

**Removed**
- The navigation charge target sensor, the duplicate target state of charge sensor and the local dealer and service data.
- The "Cloud Update at Startup" option: skipping the first poll left no entities.
- The unused legacy charger poll and the unreachable device-code step.
