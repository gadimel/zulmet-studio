"""Sound matching helpers for finding retakes (scripts/make.py lines).
mfcc(): 12 cepstral coefficients, 10 ms frames, normalised per piece.
sub_dtw(A, B): cost of the best match of A anywhere inside B, per frame of A.
On Elcan's Dec 23 recording a first take scored 2.78-2.87 against its corrected take and unrelated
pieces 3.37-3.53; make.py calls a score under 2.95 a likely retake (check it by its length and place)."""
import numpy as np
from scipy.fft import dct

def mfcc(y, sr):
    N = int(.025 * sr); H = int(.01 * sr); w = np.hamming(N)
    f = np.fft.rfftfreq(1024, 1 / sr); mel = lambda h: 2595 * np.log10(1 + h / 700)
    m = np.linspace(mel(80), mel(7000), 28); hz = 700 * (10 ** (m / 2595) - 1)
    fb = np.array([np.clip(np.minimum((f - hz[i]) / (hz[i + 1] - hz[i]), (hz[i + 2] - f) / (hz[i + 2] - hz[i + 1])), 0, None) for i in range(26)])
    F = np.array([np.abs(np.fft.rfft(y[i:i + N] * w, 1024)) ** 2 for i in range(0, len(y) - N, H)])
    C = dct(np.log(F @ fb.T + 1e-10), norm="ortho")[:, 1:13]
    return (C - C.mean(0)) / (C.std(0) + 1e-6)

def sub_dtw(A, B):
    D = np.sqrt(((A[:, None] - B[None]) ** 2).sum(2)); n, m = D.shape
    R = np.full((n + 1, m + 1), np.inf); R[0, :] = 0
    for i in range(1, n + 1):
        r = R[i - 1]; row = R[i]
        for j in range(1, m + 1):
            row[j] = D[i - 1, j - 1] + min(r[j], row[j - 1], r[j - 1])
    return R[n, 1:].min() / n
