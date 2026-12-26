# Changelog

## 0.2.0

- Introduce a Python source protocol with one shared capture and publication engine.
- Fetch same-origin HTTP(S) manifests with explicit cleartext opt-in, bounded reads and verified TLS.
- Recheck the remote generation, detect incomplete downloads and reuse verified complete content on retry.
- Export manifests and include a public synthetic example. Existing 0.1 local vaults work unchanged.
- Reject conflicting sizes for the same digest. Keep removal review and offline recovery across providers.

## 0.1.0

First public preview.

- Local folder capture with content-addressed storage and a single published head.
- Preview and review-bound removal handling, with all previous versions retained.
- Full history verification and read-back checked restores to new directories.
- Synthetic demo, JSON output and standalone Python zipapp.

Format 1 is experimental. Keep an independent backup.
