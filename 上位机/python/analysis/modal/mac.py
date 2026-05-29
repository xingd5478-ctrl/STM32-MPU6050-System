"""模态置信准则 (Modal Assurance Criterion)

MAC(i,j) = |ψ_i^H · ψ_j|^2 / (|ψ_i^H · ψ_i| · |ψ_j^H · ψ_j|)

MAC → 0 : 正交 (可区分)
MAC → 1 : 高度相关 (可能为同一模态)
"""

import numpy as np


class MAC:
    """模态置信准则矩阵计算与绘图"""

    def __init__(self, shapes, labels=None):
        """
        Parameters
        ----------
        shapes : list of 1D arrays, or ndarray (Ndof x Nmodes)
            模态振型列表或矩阵
        labels : list of str, optional
            模态标签
        """
        if isinstance(shapes, list):
            self.shapes = shapes
        else:
            # 矩阵转列表
            n_modes = shapes.shape[1] if shapes.ndim == 2 else 1
            self.shapes = [shapes[:, i] for i in range(n_modes)]

        self.labels = labels or []
        self.matrix = None
        self.compute()

    def compute(self):
        n = len(self.shapes)
        self.matrix = np.zeros((n, n))
        for i in range(n):
            vi = self.shapes[i].ravel()
            for j in range(n):
                vj = self.shapes[j].ravel()
                num = abs(np.vdot(vi, vj))**2
                den = np.vdot(vi, vi) * np.vdot(vj, vj)
                self.matrix[i, j] = num / den if den > 1e-15 else 0.0

    def diagonal_dominance(self):
        """计算对角占优比: 对角线值 / 同行最大值(不含对角线)"""
        n = self.matrix.shape[0]
        ratios = np.zeros(n)
        for i in range(n):
            row = self.matrix[i].copy()
            row[i] = 0.0
            max_off = row.max()
            if max_off > 1e-15:
                ratios[i] = self.matrix[i, i] / max_off
            else:
                ratios[i] = np.inf
        valid = np.isfinite(ratios)
        return {
            'ratios': ratios,
            'mean_ratio': float(ratios[valid].mean()) if valid.any() else np.inf,
            'quality': bool(ratios[valid].mean() > 5) if valid.any() else True,
        }

    def plot(self, ax=None, title='MAC 模态置信准则矩阵'):
        """绘制 MAC 矩阵热力图

        Parameters
        ----------
        ax : matplotlib Axes, optional
        title : str
        """
        import matplotlib.pyplot as plt
        if ax is None:
            _, ax = plt.subplots(figsize=(6, 5))
            show = True
        else:
            show = False

        n = self.matrix.shape[0]
        im = ax.imshow(self.matrix, cmap='viridis', vmin=0, vmax=1, aspect='equal')
        plt.colorbar(im, ax=ax)

        # 标注数值
        for i in range(n):
            for j in range(n):
                color = 'white' if self.matrix[i, j] < 0.7 else 'black'
                ax.text(j, i, f'{self.matrix[i, j]:.2f}',
                        ha='center', va='center', fontsize=10, color=color)

        ax.set_xlabel('模态编号')
        ax.set_ylabel('模态编号')
        ax.set_title(title)

        if self.labels and len(self.labels) == n:
            ax.set_xticks(range(n))
            ax.set_yticks(range(n))
            ax.set_xticklabels(self.labels)
            ax.set_yticklabels(self.labels)
        else:
            ax.set_xticks(range(n))
            ax.set_yticks(range(n))

        # 对角线参考线
        ax.plot([-0.5, n - 0.5], [-0.5, n - 0.5], 'w--', linewidth=1, alpha=0.5)

        if show:
            plt.tight_layout()
            plt.show()

        return ax
