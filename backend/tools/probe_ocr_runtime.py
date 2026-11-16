import inspect,json,subprocess
from pathlib import Path
import rapidocr_onnxruntime as r
from rapidocr_onnxruntime.utils import UpdateParameters
print(inspect.getsource(UpdateParameters))
print((Path(r.__file__).parent/'config.yaml').read_text())
for f in Path(r.__file__).parent.rglob('*.py'):
 if 'InferenceSession(' in f.read_text():print(str(f),f.read_text()[:16000])
print(subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,memory.used,utilization.gpu,driver_version','--format=csv,noheader'],text=True))
for root in [Path('/root/anaconda3/lib/python3.13/site-packages/nvidia'),Path('/usr/local/cuda/lib64'),Path('/usr/lib/x86_64-linux-gnu')]:
 if root.exists():print(str(root),[str(p) for p in root.rglob('libcudnn.so*')][:10])
