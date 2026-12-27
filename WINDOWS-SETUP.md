# Windows preview

Extract into a writable folder. Start the desktop or background worker with its usual launcher. Each startup checks the private runtime offline. A failed probe preserves the old environment under runtime and rebuilds it. Close Mya before repairs. A rebuild needs network and free space. The desktop also needs a functioning Edge WebView2 runtime. Python imports alone do not prove that a window can open.

Run Install Voice.cmd, Install Kaggle.cmd or Install WhatsApp.cmd only for the features you want. Restart afterward. Voice downloads model weights on first synthesis. Messaging dependency installation may require Git access. Installation does not pair accounts. To repair a broken component rerun its installer. If a damaged private uv executable prevents setup, move runtime/uv.exe aside while the app is closed and retry. Keep the rest of runtime intact.

## Recovery and failure checks

The desktop checks the [Evergreen runtime registration](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution) before Python repair.
Install or repair WebView2 when registration is missing. A valid registration
still needs a real window test. The worker skips this dependency.

Close running launchers before repair. Retry the same component after connectivity
returns or an antivirus scan releases its lock. Keep protection enabled.
Setup serializes Python repairs, checks the interpreter regardless of markers,
and moves the previous environment to a rollback folder during a rebuild.
A failed replacement is archived and the saved tree restored where possible.
A restored tree may still need repair. After a power loss run setup again and
keep the rollback folder until verification succeeds.

From a source checkout run the isolated tests in PowerShell.

~~~powershell
py -3.12 -m unittest discover -s tests -p test_installer_failures.py -v
~~~

The Windows tests substitute local command stubs in a temporary directory.
They inject registry absence, download failure, partial environments,
package failure and a locked file. The portable render case advances the
clock five hours inside a fixture handler and checks the real signed queue.
Still verify actual Windows installation, desktop launch, antivirus behaviour,
hibernate and GPU resume on the laptop.

Residual risks (Grok round 2 table, 0.11.6): sleep/suspend or power
loss mid-download can leave partial files — rerun setup, the lock
and rollback restore the previous tree; antivirus can still lock a
final extracted path — wait for the scan, then retry the same
component with protection enabled; missing PowerShell execution
policy fails loud with no silent fallback to a global Python. None
of these are proven on physical Windows yet: run the 7 Windows-only
installer tests on the laptop and ledger the result before claiming
installer robustness.
