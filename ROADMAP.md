# Roadmap

The scope of 0.1 is a single local source per vault. These are design goals, not delivery promises.

| Stage | Goal | Acceptance question |
|---|---|---|
| 0.2 | Provider interface and read-only HTTPS manifests | Can incomplete responses and source revisions be distinguished? |
| 0.3 | Optional cloud adapters | Can a clean installation authenticate without bundled credentials or private provider code? |
| 0.4 | Retention planning and isolated recovery | Can a preview prove ownership and protect all referenced data after interruption? |
| 0.5 | Scheduling helpers and private reports | Can a failed run be diagnosed offline without publishing user data? |
| Later | Further providers and a desktop interface | Can every action explain its scope and be safely cancelled? |

Destructive features require a separate opt-in design, simulated failures and provider-specific review. No cloud client, scheduled service, upload, auto-delete or account integration ships in 0.1.
