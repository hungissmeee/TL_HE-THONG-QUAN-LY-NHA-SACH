let context: AudioContext | undefined;

// Mobile browsers require audio to be enabled by a tap or key press, before
// the camera produces frames or the server confirms a scan.
export function prepareScanSound() {
  try {
    if (!context || context.state === "closed") context = new AudioContext();
    if (context.state !== "running") void context.resume().catch(() => {});
  } catch {
    // Visual confirmation still works when Web Audio is unavailable.
  }
}

export function beepOnScanSuccess() {
  const audio = context;
  // Never queue a delayed success sound while playback is blocked.
  if (!audio || audio.state !== "running") return;
  try {
    const tone = audio.createOscillator();
    const volume = audio.createGain();
    const now = audio.currentTime;
    tone.frequency.value = 1500;
    volume.gain.setValueAtTime(0, now);
    volume.gain.linearRampToValueAtTime(0.16, now + 0.005);
    volume.gain.setValueAtTime(0.16, now + 0.075);
    volume.gain.linearRampToValueAtTime(0, now + 0.1);
    tone.connect(volume).connect(audio.destination);
    tone.start(now);
    tone.stop(now + 0.1);
  } catch {
    // A sound failure must never turn an accepted scan into a failed one.
  }
}
