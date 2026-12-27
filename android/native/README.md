# Android native scaffold — honest state

**Not built or proven here.** No JDK/Android SDK proof in this
environment; no APK exists yet. The usable phone build today is the
PWA in `../` (installable from the tunnel/worker URL).

## Lite branch scope (no feature creep)
TTS + local 3B heretic chat, node-to-node job compose/status,
explicit cloud API routes (provider+model named, no silent switch),
offline queue. Everything else lives on Desktop full branch.

## Native route (Capacitor/TWA wrapper)
1. Wrap the PWA with Capacitor or a Trusted Web Activity pointing at
   the authenticated tunnel hostname.
2. Local 3B: downloadable GGUF (first-use download, size + SHA-256
   pinned in the release manifest before shipping), llama.cpp Android
   (NDK/CMake, arm64) inference. Phone RAM/thermal limits are real:
   expect short context, slow tokens, battery/heat throttling —
   measure on Jero's Pixel before claiming usable.
3. TTS: PocketTTS route if it ports cleanly, else Android TTS
   fallback (already in the PWA via speechSynthesis).
4. Identity: phone node identity.dat in app-private storage; sign
   envelopes on-device; laptop allowlists the phone public key.
5. Offline queue syncs signed envelopes when laptop reachable;
   results + voice clips return signed.

## Build proof owed
JDK + Android SDK install, APK build, install on Pixel, 3B load +
tok/s + thermal run, TTS proof, phone↔laptop job round trip.

## Smallest native proof (0.11.1 scaffold)
`proof-manifest.json` freezes the proof: pinned GGUF size+SHA-256
verified before inference (pin still pending — loader in
`node/android_proof.py` refuses unpinned/mismatched models), one
prompt with tok/s + peak RAM + TTFT + thermal-or-unknown, one TTS
sentence or honest failure, one signed envelope queued offline.
Measurement records validate via `validate_measurement`; silent
cloud fallback and unmeasured "usable" claims are refused.
Native APK/Pixel numbers remain owed — scaffold, not proof.
