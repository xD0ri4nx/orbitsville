#!/usr/bin/env python3
"""Stream CAMRAS 70 cm EME audio as 8 kHz mono s16le PCM."""

from shared.websdr import Tuning, pipe_audio

if __name__ == "__main__":
    pipe_audio(Tuning("70cm EME", 432065.0, 0.1, 3.0))
