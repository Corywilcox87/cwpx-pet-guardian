# Live commissioning checklist

Use a separate HA test instance where possible. Begin with hardware controls blank, notifications configured to a test phone, and synthetic GPS entities. Keep the vendor app available. Do not disable any production protection until the replacement has been validated.

- Install via manual copy, restart, add integration. Select two different trackers and home zone; test invalid pairing and conflicting switches.
- Confirm state changes and options reload without duplicated entities or listeners.
- Feed close good fixes outside home, then stale and distant fixes. Confirm together/uncertain/separated behavior and no false separation on missing data.
- Simulate accurate outside-home fixes for the dwell time. Confirm one departure alert. Test notification failure fallback.
- Attach real collar live switch only after read-only tests. Disable overlapping legacy automations for that hardware. Confirm wake attempts, retry cooldown, and unavailable/power-saving handling. Verify that manual pre-enabled hardware is not treated as Guardian-owned.
- Test automatic walk, manual start/end, interrupted route, stale positions, restart mid-walk, confirmed return, and history export. Verify that no missing distance becomes zero or an invented line.
- Verify home evidence is pet-specific and not a generic motion sensor; test its loss, false positive and contradictory GPS readings.
- Test stop tracking, return shutdown and hardware unavailability. Confirm safe cleanup on integration reload or unload.
- If sound is explicitly enabled, test once with collar off the animal in a safe environment; verify both stop button and best-effort timeout. Test restart during sound with collar off the animal. Do not release sound feature if stop fails in the field.
- Generate dashboard, verify map history, export and view a route offline. Test admin vs ordinary user access to export/delete.
- Check archive retention, deletion, multiple pets and separate companion devices. Verify no private data appears in logs, repository or public issue attachments.
- Test actual HACS install, upgrade and remove; record HA version, phone OS and tracker model. Document results before release.
