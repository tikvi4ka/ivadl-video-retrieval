# IVADL Assignment 3: Content-Based Video Retrieval System

## Setup

### Clone the repo
```bash
git clone [https://github.com/tikvi4ka/ivadl-video-retrieval.git]
cd ivadl-video-retrieval
```

### Python
Use python 3.12, verify: 
windows:
```powershell
py -3.12 --version
```
mac/linux:
```bash
python3.12 --version
```
or 
```bash
python --version
```
just make sure it's 3.12

### Create and activate the venv
- windows powershell: 
```bash
py -3.12 -m venv .venv  
.venv\Scripts\Activate.ps1
```
if that fails
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```
and then try again

- mac/linux:
```bash
python3.12 -m venv .venv  
source .venv/bin/activate
```

### Install PyTorch (BEFORE requirements.txt)
PyTorch is not in `requirements.txt` as it depends on hardware, so install whatever matches your pc: 
- Nvidia 50- series: 
  ```bash
  pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
  ```
- older NVIDIA GPU: 
```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
```
- no GPU/only CPU:
```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
```
windows/linux GPU check:
```bash
python -c "import torch; print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0))"
```
mac check:
```bash
python -c "import torch; print(torch.backends.mps.is_available())"
```

### Install the rest
```bash
python -m pip install --upgrade pip  
pip install -r requirements.txt
```

### FFMPEG dependency
transcoding needs the `ffmpeg` binary installed on your system (separate from the `ffmpeg-python` package):
- windows: install from [ffmpeg.org](https://ffmpeg.org/download.html) or: 
```powershell
winget install ffmpeg
```
- mac: 
```bash
brew install ffmpeg
```
- linux:
```bash
sudo pacman -S ffmpeg (Arch)
sudo apt install ffmpeg (Debian/Ubuntu) 
``` 

## Database (Qdrant)
The Qdrant vector DB is hosted on a dedicated machine and accessed over Tailscale 
>  Connection details (Tailscale IP / port) — TODO once the server is up