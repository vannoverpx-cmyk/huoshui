# Roadmap

Shipped: local versioned snapshots (0.1), a read-only provider protocol and HTTP(S) manifest synchronization (0.2).

| Stage | Goal | Acceptance question |
|---|---|---|
| 0.3 | Optional cloud adapters | Can a clean installation authenticate without bundled credentials or private provider code? |
| 0.4 | Retention planning and isolated recovery | Can a preview prove ownership and protect all referenced data after interruption? |
| 0.5 | Scheduling helpers and private reports | Can a failed run be diagnosed offline without publishing user data? |
| Later | Further providers and a desktop interface | Can every action explain its scope and be safely cancelled? |

These are design goals. Destructive features require separate opt-in, simulated failures and provider-specific review. No cloud client, scheduled service, upload, auto-delete or account integration ships in 0.2.
