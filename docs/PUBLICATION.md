# Publication checklist

Proposed repository: `Corywilcox87/cwpx-pet-guardian`. GitHub identity was verified, but no repo was created. Confirm repository name availability and maintainer's MIT license approval before publication.

1. Extract the source archive. Initialize Git (or copy into a new empty private repository first). Verify that only included source/docs/synthetic tests are tracked. Never add real HA YAML, .storage, logs, GPS traces or secrets.
2. Review privacy, safety, branding, repository metadata and permissions. Confirm the intended owner and codeowner.
3. Run all CI jobs; correct failures before advertising compatibility. Confirm the minimum tested HA version and update hacs.json accordingly.
4. Install on a separate Home Assistant test instance. Complete the pilot checklist. On a real tracker, keep competing automations disabled for the tested switches; never operate both Guardian and the legacy automation at once.
5. Only after the gates pass, make the repository public and create a prerelease tagged `v0.1.0-beta.1`. The tag must agree with manifest version. Enable Issues, private vulnerability reporting and release notes. Set repository topics home-assistant, hacs, pet-tracking, tractive.
6. Add to HACS as a custom integration repo and test install, upgrade and uninstall from a clean HA system. A custom repository is not automatically listed in the default HACS catalogue. Apply for default inclusion separately after stable QA.

Suggested short listing: "Privacy-first pet tracking for Home Assistant: companion distance, departure alerts, live GPS requests and walk history."

Release gates: local engine and simulated orchestration tests PASS; local Python compile PASS; live HA smoke, HACS/hassfest, hardware commands, alert dwell and end-to-end route export NOT RUN in authoring environment. Do not mark final stable until passed.
