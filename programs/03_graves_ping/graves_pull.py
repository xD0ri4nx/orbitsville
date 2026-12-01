"""Stream the CAMRAS GRAVES receiver as 8 kHz mono s16le PCM."""

from shared.websdr import Tuning, pipe_audio, receiver_urls

# CAMRAS recommends placing the carrier at +1.5 kHz in the USB passband.
TUNING = Tuning("graves", 143048.5, 0.3, 2.7)
CARRIER_HZ = 1500

if __name__ == "__main__":
    pipe_audio(TUNING, endpoints=receiver_urls("ORBITSVILLE_GRAVES_SDRS"))
