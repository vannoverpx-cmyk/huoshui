# Security policy

Only the latest tagged release is maintained during 0.x. Report security-sensitive defects using [private vulnerability reporting](https://github.com/vannoverpx-cmyk/huoshui/security/advisories/new). If unavailable, open a minimal issue requesting a private channel without exploit details, paths, secrets or data.

## Remote origins

Treat the vault configuration and publisher as trusted inputs. Never pass arbitrary URLs to a privileged service. Both public and private hosts can be reached. This tool does not sandbox DNS or enforce network isolation. The publisher sees requested paths, client IP and request timing. The client uses direct GET requests without redirects, cookies, credentials or automatic proxy configuration.

Use HTTPS and a trusted manifest generation. The client requires a matching certificate subject alternative name. Cleartext HTTP offers no protection against modification by the network. A hash from the same origin checks consistency, not publisher identity. Request paths and manifests must not contain secrets. Only export manifests of material you are entitled to publish. Review filenames and hashes before distribution. The manifest command includes hidden files and does not upload anything.

## Trust boundary

Use a private local filesystem and trusted source, vault, destination and parent directories. Local mode never contacts an origin. HTTP(S) mode reads from the configured host. There is no credential store. Do not process untrusted vaults. Never give a concurrent attacker write access. Keep the source quiet and the restore destination reserved for the duration of an operation.

- The vault is plaintext. It stores source paths, filenames, bytes and historical revisions. Terminal output and JSON can expose names and hashes. Do not attach any of them to public issues.
- Content checks detect accidental changes. Anyone with write access can replace HEAD and fabricate a new history. HuoShui has no signing or encryption.
- Locks coordinate cooperating writers. Link checks and inventory comparisons cannot prevent every filesystem race, mount alias or hard-link substitution. Avoid bind mounts, junctions, network shares and cloud-synced folders.
- File contents and directory structure are preserved. Permissions, ACLs, alternate streams, hard-link relationships, sparse allocation, timestamps and extended attributes are outside the format. Set restrictive permissions on the restore parent.
- Publication uses local rename semantics. A changing source is not a transactional database snapshot. Closing writers or exporting a consistent dump is necessary.
- This tool does not erase old data. A credential accidentally captured must be revoked. Keep independent backups and verify restores.

For examples and tests, generate synthetic content in an empty directory. Never contribute real vaults, support archives or authentication material.
