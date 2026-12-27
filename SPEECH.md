# Mya-03 resident speech prototype

Install the optional Voice component first (see installer PR #14). The CPU process starts on demand. It loads one model and one reference state, cloning the state for each utterance. The application owns one bounded queue and one writer to the private subprocess. JSON lines travel over inherited pipes. No listening port is opened.

A chat reply carries its queue sequence. Only that sequence can attach a clip to the original message object. Unaddressed requests select notifications only. A generated file is checked by the WAV reader before use. Only media events acknowledge playback. Cancelling drops outstanding work and stops playback. Cancelling active synthesis kills the child so the next line starts a new one. Idle interruptions retain the model. Child failure or timeout fails the request without pretending speech succeeded. Environment overrides (for example a rotated Hugging Face token) respawn the resident child; unchanged overrides reuse it, so a stale token does not stay resident.

Limits for this draft

- Desktop only. The worker has no playback device integration. Startup briefing is drained separately. Continuous delivery of other background notifications still needs integration.
- The browser can refuse automatic playback. Acknowledgements are in memory. Synthesis is whole-clip and not streaming.
- The real subprocess tests copy the shipped sample as an explicit fixture. They exercise IPC and WAV decoding only. Confirm actual model access, CPU use, reference-state copying, time to first and second clip and audible interruption on Windows.
- Verify two consecutive replies, regenerate during synthesis and switch routes. Confirm the clip transcript, matching reply, wave shape and actual playback events. Keep private voice prerequisites on the laptop.

Artwork produced with a custom model via MGPU
