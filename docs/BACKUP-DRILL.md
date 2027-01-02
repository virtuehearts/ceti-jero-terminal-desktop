# Practice recovering your node on Windows

Use a trusted copy of this release. Close the desktop and background worker first. Finish or review pending WhatsApp deliveries before moving computers. The backup excludes WhatsApp sessions and outgoing messages, vault credentials, downloaded models and chats.

## Save a recovery file

1. In File Explorer open the installed folder containing app.py. Right-click in the folder and choose **Open in Terminal**. Use PowerShell.
2. Run the command below. Pick a new filename if a backup already exists. Type a unique passphrase twice. Nothing appears as you type. Use five random unrelated words and at least 16 characters. Store the words in a password manager separately from the backup.

```powershell
.\runtime\env\Scripts\python.exe -m tools.node_backup export "$HOME\CETI-recovery.bin" --home "$env:LOCALAPPDATA\Darknet.ca Labs\CETI-Jero-terminal"
```

3. Record the printed node ID separately. Keep the encrypted file on secure offline storage. It protects your signing identity, policy, ledger, schedules, selected settings and replay records. Never send the file or words in chat.

## Practice without touching the running installation

1. Keep the same terminal open. Extract a second clean release into a **new** folder called CETI-Drill under your Windows user folder. Check that CETI-Drill contains app.py directly. Do not launch it.
2. Run the following lines. Enter the saved node ID and recovery words when asked.

```powershell
$python = (Resolve-Path .\runtime\env\Scripts\python.exe).Path
$node = Read-Host "Saved node ID"
Set-Location "$HOME\CETI-Drill"
& $python -m tools.node_backup restore "$HOME\CETI-recovery.bin" --home "$HOME\CETI-Drill\practice-profile" --expected-node $node
```

3. Compare the printed restored ID with your record. A match completes the drill. Never run both copies. The practice folder contains the restored private identity. Secure it like the original and remove the practice copy when finished.

For an actual move use an unused checkout and the real, empty identity folder on the new computer instead of practice-profile. Never overwrite an existing identity. Pair WhatsApp again and configure the vault separately.

## If recovery stops

- **Wrong passphrase** — check capital letters and spaces.
- **Wrong node ID** — check your separately saved ID and select the matching file.
- **Truncated** — copy the entire file again.
- **Tampered or damaged** — stop and use a trusted backup. Never edit the file.
- **Legacy backup** — older files cannot distinguish damage from wrong words. Check both before proceeding.
