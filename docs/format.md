# Vault format 1

All control files are canonical UTF-8 JSON with sorted keys, compact separators and one trailing LF. SHA-256 hex identifiers use 64 lowercase characters. The directory layout is an implementation format, not a stable external API.

```text
vault/
  config.json        format 1 local path or format 2 HTTP(S) origin and limits
  writer.lock        byte used by the OS writer lock
  HEAD               {"snapshot":null} or the latest manifest ID
  snapshots/<id>.json
  objects/<sha256>
```

A manifest records format, creation time in UTC, previous manifest ID or null, relative directory paths (parents first), and a file map. Each file has a content SHA-256 and length in bytes. Manifest IDs hash canonical manifest bytes. Only records reachable from HEAD are published. A review value hashes the parent ID and the proposed files and directories, excluding the timestamp.

## Writer protocol

1. Take an OS lock. For HTTP(S), read the remote manifest and fetch it again after staging. For a local source, check the current manifest, capture file identities, hash content and compare a second inventory.
2. Return a preview or block unapproved removals before storing anything.
3. Verify existing objects. Stage new ones, flush and re-read them, then rename into place.
4. Recheck the source inventory. Write and validate the manifest, then replace HEAD in the same directory. An unchanged tree reuses its snapshot.
5. Release the lock on handle close. Readers only use immutable objects.

POSIX directory flushes are attempted after renames. Filesystem behavior on power loss varies. Atomic replacement does not guarantee durability against all hardware failures. An error after replacement can mean the new head is already visible. Always recheck history.

## What is checked

Names are compared for normalized Unicode and case-fold collisions. Symlinks, Windows reparse points, device names, path traversal and special files are rejected. Neither captured paths nor content are secrets once the vault is readable. A content hash provides integrity checking against accidental damage, not authentication of a writer.
