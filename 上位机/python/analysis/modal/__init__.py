"""模态分析工具箱

包含 FDD (频域分解)、MAC (模态置信准则)、阻尼估计、3D振型可视化。
"""

from .fdd import FDD
from .mac import MAC
from .damping import half_power_damping, log_dec_damping, efdd_damping, batch_compare_damping
