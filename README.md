# CWPX Pet Guardian

![Pet Guardian icon](custom_components/cwpx_pet_guardian/brand/icon.png)

**Private pet-location intelligence for Home Assistant.** Inspired by Phoenix, a real-world pet tracking project, without bundling his data or configuration.

> **0.1.0-beta.1 — public beta candidate, not a verified release.** The standalone location/route and simulated orchestration tests pass locally. Home Assistant runtime validation, CI and a real collar/phone pilot remain release gates. Use the vendor app as your primary pet-tracking system.

## What it does

- Two-step configuration wizard: pet GPS entity, companion GPS entity, home zone, optional tracker controls and mobile notifications.
- Separate home/away/uncertain and together/separated/uncertain indicators, with an accuracy-aware distance.
- Confirmed departure notifications; optional live GPS, LED, and retry when selected switches become available.
- Optional wake attempt after a **pet-specific** home-presence sensor stops detecting the pet; no missing alert from this alone. Unconfirmed wake requests expire after ten minutes.
- Automatic accompanied walk sessions outside the configured home-zone radius; manual start/end buttons, persisted walk history, pet/phone GPS observations and measured partial route distance.
- Configurable GPS accuracy, age, confirmation times, retention and optional phone refresh requests.
- Optional read-only indoor-location sensor (e.g. a pre-existing identity-aware Frigate/Bluetooth integration).
- Native virtual device, controls, metrics, dashboard configuration generator, administrator-only walk export and an offline route viewer.
- Multiple independent entries with distinct pet GPS entities and hardware switches.

No separate server, tracker login, API key, CWPX account, cloud service or EspoCRM is needed. It uses entities/actions already present in your own Home Assistant.

## Requirements

Home Assistant 2026.1 or later is the initial **target** (not yet tested across that range); the first supported version will be confirmed after CI and a live pilot. For Tractive, install the official [Tractive integration](https://www.home-assistant.io/integrations/tractive/) and meet its current account/subscription requirements. Configure the [Home Assistant Companion app](https://companion.home-assistant.io/) with location permission and background updates. Both GPS entities must provide latitude, longitude and positive GPS accuracy in meters. The optional switches must actually be exposed by your tracker.

## Install after repository publication

1. Install HACS if needed. Add `https://github.com/Corywilcox87/cwpx-pet-guardian` under HACS → Custom repositories, category Integration. (Repository URL is reserved in this candidate's metadata; it is not published by this package.)
2. Download CWPX Pet Guardian, restart Home Assistant, then Settings → Devices & services → Add integration → CWPX Pet Guardian.
3. Choose the pet tracker, your companion GPS tracker and home zone. Select only the correct optional tracker switches and a notification action. Review the defaults.
4. Open the Guardian virtual device to see the entities and buttons. Repeat for other pets if desired.

Manual alternative: copy only `custom_components/cwpx_pet_guardian/` into your Home Assistant configuration's `custom_components/`, restart and add the integration. Do not copy your private Phoenix automations into a public GitHub repository.

## Dashboard and route history

The integration doesn't overwrite existing dashboards. In Developer Tools → Actions, run `cwpx_pet_guardian.generate_dashboard` selecting your Guardian config entry. Its response contains `dashboard` with actual entity IDs. Create a new dashboard in Settings → Dashboards, open its raw configuration editor and paste the contents of the dashboard object as YAML/JSON. The generated native map displays recent tracker history when Recorder includes your tracker entities. It is not a saved-walk route viewer.

Run `cwpx_pet_guardian.export_walk` with your Guardian entry to retrieve the latest completed walk; optionally provide a walk ID from the administrator-only `cwpx_pet_guardian.walk_history` action. Save the returned data as JSON, then open `examples/route-viewer.html` locally in a browser and load that JSON. The viewer plots both tracks, gaps and individual observations without online map tiles. It uses no network connection. Do not share exported GPS data publicly. The export and delete actions require an authenticated HA administrator.

## Safety and accuracy

GPS observations can be stale or inaccurate; Home Assistant's state update time is not guaranteed to be the tracker hardware's fix time. Guardian deliberately treats unchanged coordinates as aging observations, rather than pretending the pet is still there. Two stale locations, unrelated BLE signals and unidentified camera cats do not establish proximity. A zone radius may include nearby streets; small walks or walks during a GPS gap can require manual start/end. The app requests hardware commands but cannot force a sleeping/offline tracker to wake. Switch commands are best-effort. When returning home, Guardian attempts to turn off switches it activated, not switches already on before its command. Missing alerts are evidence-based indications only.

Sound is **manual, opt-in and best-effort**, with a requested 10-second cutoff and restart recovery; the hardware or network can fail to honor stop requests. Never rely on automation to stop an audible alarm. Keep the vendor app available. No automatic sound or repeating sound loops are shipped in this candidate.

Walk distance is the sum of usable collar segments, not necessarily total distance. Missing samples and implausible jumps are not bridged; the phone route is distinct and never substituted for the collar route. No measured segment yields unavailable distance, not zero. Completed histories last 30 days by default, up to 100 walks, with a 5,000-point cap per source per walk. Active sessions time out after 12 hours.

## Privacy

Guardian stores route coordinates under HA's local `.storage` directory, not in public dashboard attributes. The admin export intentionally contains sensitive GPS data. Home Assistant Recorder, backups and vendor apps may retain their own independent history. Clearing Guardian history only deletes its own history. See [privacy](docs/PRIVACY.md).

## Develop and release

Run `python -m unittest discover -s tests -p 'test_*.py' -v` and `python -m compileall -q custom_components`. GitHub Actions also defines HA smoke, hassfest and HACS validation jobs. Follow [publication checklist](docs/PUBLICATION.md) and [pilot test plan](docs/PILOT.md). See [changelog](CHANGELOG.md).

Future scope: automatic dashboard provisioning, richer archived-route dashboard card, optional wellness integrations for food/water/weight, first-class Bluetooth/camera identification and an optional protected CRM connector.

Unofficial community integration; not affiliated with Tractive or Home Assistant. MIT license, proposed for owner review before publication.
