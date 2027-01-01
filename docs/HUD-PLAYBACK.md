# HUD playback

The desktop uses HUD_POSES in index.html. node.presence.STATES lists accepted names. Home uses a full-body still until the body video is ready. The rail uses its matching head outside Home. The speaking pose does not drive the mouth. Only playback samples do that.

State | Body loop | Still | Head
---|---|---|---
idle | standing | standing | neutral
thinking | listening | listening | listening
checking | checking | technician | curious
speaking | explaining | explaining | speaking
listening | listening | listening | listening
parked | parked | listening | worried
error | error | listening | worried
alert | alert | listening | worried
empty_queue | empty | standing | pleased
offline | offline | standing | neutral
stale | offline | standing | neutral
muted | standing | standing | neutral
music | standing | standing | neutral
empty | empty | standing | pleased
unknown | none | standing | neutral

A stale heartbeat also suppresses playback. Music and mute are voice/system labels and reuse the idle pose. Listening shares the thinking clips. The legacy concerned set stays validated but is never used for parked or error. Checking uses the standing source in the scan clip and the technician still on fallback. The mouth coordinates only apply to explaining and speaking.
