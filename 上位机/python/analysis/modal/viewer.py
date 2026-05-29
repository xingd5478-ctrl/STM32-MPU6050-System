"""3D 模态振型动画查看器

使用 matplotlib 的 3D 工具渲染结构变形动画。
"""

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation


class ModeShapeViewer:
    """3D 模态振型动画查看器

    接受节点坐标、单元连接和振型位移，渲染结构变形动画。
    """

    def __init__(self, nodes, elements, mode_shapes, mode_freqs=None,
                 scale=1.0, title='模态振型'):
        """
        Parameters
        ----------
        nodes : ndarray (N_nodes x 3)
            节点坐标
        elements : ndarray (N_elements x 2)
            单元连接 (节点索引, 0-based)
        mode_shapes : ndarray (N_nodes*3 x N_modes) or list
            振型位移 [dx1, dy1, dz1, dx2, ...] 每列一个模态
        mode_freqs : list of float, optional
            各模态频率
        scale : float
            变形缩放比例
        title : str
        """
        self.nodes = np.asarray(nodes, dtype=float)
        self.elements = np.asarray(elements, dtype=int)
        self.mode_freqs = mode_freqs or []

        if isinstance(mode_shapes, list):
            self.mode_shapes = [np.asarray(m).ravel() for m in mode_shapes]
        else:
            ms = np.asarray(mode_shapes)
            if ms.ndim == 1:
                self.mode_shapes = [ms]
            else:
                self.mode_shapes = [ms[:, i] for i in range(ms.shape[1])]

        self.n_modes = len(self.mode_shapes)
        self.scale = scale
        self.title = title
        self.current_mode = 0
        self.anim = None

    def animate(self, mode_index=0, interval=50, scale=None):
        """播放指定模态的变形动画

        Parameters
        ----------
        mode_index : int
            模态索引
        interval : int
            帧间隔 (ms)
        scale : float, optional
            变形缩放
        """
        if scale is None:
            scale = self.scale

        fig = plt.figure(figsize=(10, 8))
        ax = fig.add_subplot(111, projection='3d')

        mode_vec = self.mode_shapes[mode_index]
        displacements = mode_vec.reshape(-1, 3)

        def animate_frame(frame):
            ax.clear()
            amp = np.sin(2 * np.pi * frame / 30) * scale

            # 变形后的节点位置
            deformed = self.nodes + displacements * amp

            # 绘制单元
            for elem in self.elements:
                x = [deformed[elem[0], 0], deformed[elem[1], 0]]
                y = [deformed[elem[0], 1], deformed[elem[1], 1]]
                z = [deformed[elem[0], 2], deformed[elem[1], 2]]
                ax.plot(x, y, z, 'b-', linewidth=1.5, alpha=0.6)

            # 绘制节点
            ax.scatter(deformed[:, 0], deformed[:, 1], deformed[:, 2],
                       c='r', s=30, alpha=0.8)

            # 原始结构 (灰色虚线)
            for elem in self.elements:
                x = [self.nodes[elem[0], 0], self.nodes[elem[1], 0]]
                y = [self.nodes[elem[0], 1], self.nodes[elem[1], 1]]
                z = [self.nodes[elem[0], 2], self.nodes[elem[1], 2]]
                ax.plot(x, y, z, 'gray', linewidth=1, alpha=0.4, linestyle='--')

            # 设置轴
            max_range = np.max(np.abs(self.nodes)) + scale
            ax.set_xlim(-max_range, max_range)
            ax.set_ylim(-max_range, max_range)
            ax.set_zlim(-max_range, max_range)
            ax.set_xlabel('X')
            ax.set_ylabel('Y')
            ax.set_zlabel('Z')

            freq_str = f'{self.mode_freqs[mode_index]:.2f} Hz' if self.mode_freqs else ''
            ax.set_title(f'{self.title} - 模态 {mode_index+1} {freq_str}\n'
                         f'振幅: {amp/scale:.2f}')
            ax.view_init(elev=30, azim=45)
            return ax

        self.anim = FuncAnimation(fig, animate_frame, frames=60,
                                  interval=interval, repeat=True)
        plt.tight_layout()
        plt.show()
        return self.anim

    def plot_mode(self, mode_index=0, ax=None, scale=None):
        """静态显示单模态变形 (绘制正负最大位移)

        Parameters
        ----------
        mode_index : int
        ax : matplotlib Axes3D, optional
        scale : float, optional
        """
        if scale is None:
            scale = self.scale

        if ax is None:
            fig = plt.figure(figsize=(10, 8))
            ax = fig.add_subplot(111, projection='3d')
            show = True
        else:
            show = False

        mode_vec = self.mode_shapes[mode_index]
        displacements = mode_vec.reshape(-1, 3)

        for amp_mult, color, alpha in [(1.0, '#F44336', 0.8), (-1.0, '#2196F3', 0.8)]:
            amp = amp_mult * scale
            deformed = self.nodes + displacements * amp

            for elem in self.elements:
                x = [deformed[elem[0], 0], deformed[elem[1], 0]]
                y = [deformed[elem[0], 1], deformed[elem[1], 1]]
                z = [deformed[elem[0], 2], deformed[elem[1], 2]]
                ax.plot(x, y, z, color=color, linewidth=1.5, alpha=alpha)

        # 原始结构
        for elem in self.elements:
            x = [self.nodes[elem[0], 0], self.nodes[elem[1], 0]]
            y = [self.nodes[elem[0], 1], self.nodes[elem[1], 1]]
            z = [self.nodes[elem[0], 2], self.nodes[elem[1], 2]]
            ax.plot(x, y, z, 'gray', linewidth=1, alpha=0.5, linestyle='--')

        freq_str = f'{self.mode_freqs[mode_index]:.2f} Hz' if self.mode_freqs else ''
        ax.set_title(f'{self.title} - 模态 {mode_index+1} {freq_str}')
        ax.set_xlabel('X')
        ax.set_ylabel('Y')
        ax.set_zlabel('Z')
        ax.view_init(elev=30, azim=45)

        if show:
            plt.tight_layout()
            plt.show()
        return ax
