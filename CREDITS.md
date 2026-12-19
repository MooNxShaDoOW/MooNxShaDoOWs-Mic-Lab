# Credits

**MooNxShaDoOW's Mic Lab** - made by MooNxShaDoOW. MIT licence (see LICENSE).

## Inside this folder

- **DeepFilterNet3** (the voice cleaner) - Hendrik Schröter et al., *DeepFilterNet: Perceptually Motivated Real-Time
  Speech Enhancement* - https://github.com/Rikorose/DeepFilterNet - MIT or Apache-2.0
  (licences in `models/`).
- **Streaming ONNX export** of DeepFilterNet3 (`models/denoiser_model.onnx`) - the *torchDF* work by grazder,
  https://github.com/grazder/DeepFilterNet (branch `torchDF_main`) - same MIT / Apache-2.0 licence.

## Downloaded by Setup

| Package | Licence |
|---|---|
| DeepFilterNet3 voice cleaner model (this repository, `models/`, pinned + fingerprint-checked) | MIT / Apache-2.0 |
| Python 3.12 embeddable (python.org) | PSF License |
| numpy | BSD-3-Clause |
| onnxruntime (Microsoft) | MIT |
| sounddevice + PortAudio | MIT |
| cffi | MIT |
| pystray | LGPL-3.0 |
| Pillow | MIT-CMU (HPND) |
| six | MIT |
| Microsoft WebView2 SDK (nuget.org, for the Mic Lab's window) | BSD-3-Clause |

## Not included - installed by you

- **VB-CABLE** - virtual audio cable by VB-Audio Software (https://vb-audio.com/Cable/). Donationware; get it
  from its official page. The Mic Lab only sends sound to it.

No copyrighted audio is used or shipped: the tests make their own synthetic "speech" and noise.
