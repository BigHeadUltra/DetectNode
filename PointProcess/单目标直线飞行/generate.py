"""
单目标直线飞行场景 — 点云数据生成器
====================================
场景描述：单架无人机沿直线轨迹匀速飞行
空域范围：[0, 1000]³ m，有效飞行区：[100, 900]³ m
帧数：200 帧，时间步长：0.5 s/帧，飞行速度：5 m/s
目标点数：20 pts/目标，杂波点数：500 pts/帧
输出目录：output/
"""

import os
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401

# ──────────────────────────────────────────────────────────────────────────────
# 全局参数
# ──────────────────────────────────────────────────────────────────────────────
NUM_FRAMES   = 200          # 总帧数
DT           = 0.5          # 时间步长 (s)
SPEED        = 5.0          # 飞行速度 (m/s)
N_TARGET     = 20           # 每帧目标点数
N_CLUTTER    = 500          # 每帧杂波点数
TARGET_STD   = 0.4          # 目标点云高斯噪声标准差 (m)

SCENE_BOUNDS = np.array([[0, 1000], [0, 1000], [0, 1000]], dtype=float)  # 空域范围

# 直线轨迹参数
LINEAR_START     = np.array([200.0, 300.0, 500.0])
LINEAR_DIRECTION = np.array([1.0,   0.5,   0.0])   # 归一化前的方向向量

# 字体设置（支持中文）
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ──────────────────────────────────────────────────────────────────────────────
# 轨迹类
# ──────────────────────────────────────────────────────────────────────────────
class LinearTrajectory:
    """匀速直线轨迹"""

    def __init__(self, start: np.ndarray, direction: np.ndarray, speed: float):
        self.start = np.asarray(start, dtype=float)
        d = np.asarray(direction, dtype=float)
        self.unit_dir = d / np.linalg.norm(d)
        self.speed = speed

    def position(self, t: float) -> np.ndarray:
        return self.start + self.unit_dir * self.speed * t


# ──────────────────────────────────────────────────────────────────────────────
# 点云帧生成
# ──────────────────────────────────────────────────────────────────────────────
def generate_frame(target_pos: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    生成一帧点云数据。
    返回: (points, labels)
      - points: (N, 3) float32
      - labels: (N,)  int   0=杂波, 1=目标
    """
    rng = np.random.default_rng()

    # 目标点（高斯分布聚类）
    t_pts = rng.normal(loc=target_pos, scale=TARGET_STD, size=(N_TARGET, 3)).astype(np.float32)
    t_lbl = np.ones(N_TARGET, dtype=int)

    # 杂波点（空域内均匀分布）
    c_pts = rng.uniform(
        low=SCENE_BOUNDS[:, 0], high=SCENE_BOUNDS[:, 1], size=(N_CLUTTER, 3)
    ).astype(np.float32)
    c_lbl = np.zeros(N_CLUTTER, dtype=int)

    points = np.vstack([t_pts, c_pts])
    labels = np.concatenate([t_lbl, c_lbl])
    return points, labels


# ──────────────────────────────────────────────────────────────────────────────
# PCD 写入（PCL 兼容 ASCII 格式 v0.7）
# ──────────────────────────────────────────────────────────────────────────────
def write_pcd(filepath: str, points: np.ndarray):
    n = len(points)
    header = (
        "# .PCD v0.7 - Point Cloud Data file format\n"
        "VERSION 0.7\n"
        "FIELDS x y z\n"
        "SIZE 4 4 4\n"
        "TYPE F F F\n"
        "COUNT 1 1 1\n"
        f"WIDTH {n}\n"
        "HEIGHT 1\n"
        "VIEWPOINT 0 0 0 1 0 0 0\n"
        f"POINTS {n}\n"
        "DATA ascii\n"
    )
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(header)
        for p in points:
            f.write(f"{p[0]:.4f} {p[1]:.4f} {p[2]:.4f}\n")


# ──────────────────────────────────────────────────────────────────────────────
# 主生成流程
# ──────────────────────────────────────────────────────────────────────────────
def main():
    traj = LinearTrajectory(LINEAR_START, LINEAR_DIRECTION, SPEED)

    positions = []   # 每帧目标真实位置
    index_records = []

    print(f"开始生成 {NUM_FRAMES} 帧数据 ...")
    for i in range(NUM_FRAMES):
        t = i * DT
        pos = traj.position(t)
        points, labels = generate_frame(pos)

        fname = f"frame_{i:04d}.pcd"
        fpath = os.path.join(OUTPUT_DIR, fname)
        write_pcd(fpath, points)

        positions.append(pos.tolist())
        index_records.append({
            "frame": i,
            "time": round(t, 3),
            "file": fname,
            "drone_true_position": pos.tolist(),
            "n_points": len(points),
        })

        if (i + 1) % 50 == 0:
            print(f"  已生成 {i + 1}/{NUM_FRAMES} 帧")

    # 写入 index.json
    index_path = os.path.join(OUTPUT_DIR, "index.json")
    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(
            {"scenario": "单目标直线飞行", "num_frames": NUM_FRAMES,
             "dt": DT, "speed": SPEED, "frames": index_records},
            f, ensure_ascii=False, indent=2
        )
    print(f"index.json 已写入: {index_path}")

    # ── 绘制分析图 ──────────────────────────────────────────────────────────
    positions = np.array(positions)
    times = np.arange(NUM_FRAMES) * DT

    _plot_trajectory(positions)
    _plot_position_time(positions, times)
    print("分析图已保存。")


def _plot_trajectory(positions: np.ndarray):
    """三维轨迹示意图"""
    fig = plt.figure(figsize=(10, 8))
    ax = fig.add_subplot(111, projection="3d")

    ax.plot(positions[:, 0], positions[:, 1], positions[:, 2],
            "b-", linewidth=2, label="飞行轨迹")
    ax.scatter(*positions[0], color="green", s=80, zorder=5, label="起点")
    ax.scatter(*positions[-1], color="red",  s=80, zorder=5, label="终点")

    ax.set_xlim(0, 1000); ax.set_ylim(0, 1000); ax.set_zlim(0, 1000)
    ax.set_xlabel("X (m)"); ax.set_ylabel("Y (m)"); ax.set_zlabel("Z (m)")
    ax.set_title("单目标直线飞行 — 三维轨迹")
    ax.legend()
    plt.tight_layout()

    out = os.path.join(OUTPUT_DIR, "trajectory_analysis.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"trajectory_analysis.png -> {out}")


def _plot_position_time(positions: np.ndarray, times: np.ndarray):
    """XYZ 分量随时间变化曲线"""
    fig, axes = plt.subplots(3, 1, figsize=(12, 8), sharex=True)
    labels_ax = ["X (m)", "Y (m)", "Z (m)"]
    colors    = ["tab:blue", "tab:orange", "tab:green"]

    for idx, (label, color) in enumerate(zip(labels_ax, colors)):
        axes[idx].plot(times, positions[:, idx], color=color, linewidth=1.5)
        axes[idx].set_ylabel(label)
        axes[idx].grid(True, alpha=0.4)

    axes[-1].set_xlabel("时间 (s)")
    fig.suptitle("单目标直线飞行 — 位置-时间曲线")
    plt.tight_layout()

    out = os.path.join(OUTPUT_DIR, "position_time_curves.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"position_time_curves.png -> {out}")


if __name__ == "__main__":
    main()
