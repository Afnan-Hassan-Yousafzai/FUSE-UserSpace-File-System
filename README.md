# PULSE FS

**An encrypted userspace filesystem with a PyQt6 control panel**  
Python · FUSE · AES-GCM · Desktop systems

What happens between saving a text file and writing bytes to disk? PULSE FS makes that path visible. The desktop dashboard manages a mounted folder, displays activity and lets you experiment with locking a vault while a Python FUSE backend handles file operations.

> [!WARNING]
> Use disposable data in an isolated test environment. This educational prototype is not suitable for storing secrets or irreplaceable files. Start with clean runtime state. Do not reuse bundled credentials, storage, logs or executables.

## From editor to storage

```mermaid
flowchart TD
    A[PyQt6 dashboard] -->|File operation| B[Mounted PULSE_FS folder]
    C[Local editor] --> B
    B --> D[FUSE callbacks]
    D --> E{Vault accessible?}
    E -->|No| F[Reject operation]
    E -->|Yes| G[Read or update file contents]
    G <--> H[AES-GCM content processing]
    H <--> I[Backing directory]
    D --> J[Activity log]
    I <-.-> K[Optional rclone sync]
```

The desktop application starts its own FUSE implementation in a background thread. It shares a repository with a smaller command-line implementation. The two have different mount locations and file-operation handlers.

| Entry point | What to inspect |
| --- | --- |
| [gui.py](gui.py) | Setup, sign-in, dashboard, embedded FUSE callbacks, lock state, credential changes and optional sync |
| [main.py](main.py) | Foreground command-line mount at `mount_point` |
| [src/crypt_fs.py](src/crypt_fs.py) | Standalone file operations, activity logging and write counting |
| [src/crypto_manager.py](src/crypto_manager.py) | Standalone content encryption and configuration handling |

## Try a local round trip

Use Linux with Python 3, a graphical session, FUSE 2-compatible libraries and permission to mount a userspace filesystem. The commands below create a separate lab directory from a checkout. They intentionally copy only source, dependency metadata and artwork.

```bash
lab=$(mktemp -d)
cp gui.py main.py requirements.txt map.jpg vault.jpg "$lab/"
mkdir "$lab/src"
cp src/crypt_fs.py src/crypto_manager.py "$lab/src/"
cd "$lab"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python gui.py
```

1. Complete setup using throwaway credentials. Confirm the mount with `mountpoint PULSE_FS` before creating anything.
2. Save a short file containing `pulse test 01`. Reopen it from the dashboard and compare the contents.
3. Edit the text, save it and reopen it. Inspect the activity log for the corresponding file operations.
4. Lock the vault and check access, then unlock and verify the file again. Close the dashboard and confirm the mount is released before ending the session.

Keep the CLI and desktop demos in separate directories. Never run both against the same backing store.

## Limits worth testing

| Design choice | Consequence |
| --- | --- |
| Whole-file updates | Partial writes may require reading and rewriting the file. Reads request at most 10,000,000 backing bytes at a time. Keep test files small. |
| Write-count heuristic | More than 15 writes in a five-second window can trigger the desktop lock. A busy editor can also trigger it. This is not a malware classifier. |
| Configuration-dependent key handling | Missing configuration can lead to a fallback key. Treat setup, restart and recovery as unverified until a round trip succeeds across sessions. |
| Visible file metadata | Content encryption does not hide filenames, activity logs or access patterns. |
| Cloud mirroring | The buttons invoke `rclone sync` with a configured Google Drive target. Sync can remove destination files. Leave it disabled for the local demo. |

## Before considering real data

Separate secret material from the checkout, reject invalid configuration, test interrupted writes and recovery, and verify large-file and concurrent access. Check both implementations independently.

## Credits and license

[Afnan Hassan](https://github.com/Afnan-Hassan-Yousafzai) · [MIT License](LICENSE)

Include the copyright and permission notice in copies or substantial portions of the software. Third-party assets and dependencies retain their own terms.
