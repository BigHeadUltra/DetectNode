"""
三方向直线飞行场景 — 点云数据生成器
======================================
场景描述：三架无人机分别沿三个不同方向匀速直线飞行
          每帧 PCD 包含 3 个目标聚类 + 500 杂波，共 560 点
空域范围：[0, 1000]³ m，有效飞行区：[100, 900]³ m
帧数：200 帧，时间步长：0.5 s/帧，飞行速度：5 m/s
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
NUM_FRAMES   = 200
DT           = 0.5
SPEED        = 5.0
N_TARGET     = 20        # 每个目标聚类的点数
N_CLUTTER    = 500
TARGET_STD   = 0.4

SCENE_BOUNDS = np.array([[0, 1000], [0, 1000], [0, 1000]], dtype=float)

# 三条轨迹参数 (start, direction)
TRAJECTORIES = [
    {"name": "目标A", "start": [200.0, 400.0, 400.0], "direction": [1.0,  0.2,  0.1]},
    {"name": "目标B", "start": [400.0, 200.0, 500.0], "direction": [0.2,  1.0,  0.1]},
    {"name": "目标C", "start": [500.0, 600.0, 200.0], "direction": [0.1, -0.1,  1.0]},
]
TARGET_COLORS = ["tab:red", "tab:blue", "tab:green"]

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ──────────────────────────────────────────────────────────────────────────────
# 轨迹类
# ──────────────────────────────────────────────────────────────────────────────
class LinearTrajectory:
    def __init__(self, start, direction, speed):
        self.start = np.asarray(start, dtype=float)
        d = np.asarray(direction, dtype=float)
        self.unit_dir = d / np.linalg.norm(d)
        self.speed = speed

    def position(self, t: float) -> np.ndarray:
        return self.start + self.unit_dir * self.speed * t


# ──────────────────────────────────────────────────────────────────────────────
# 点云帧生成（多目标）
# ──────────────────────────────────────────────────────────────────────────────
def generate_frame(target_positions: list) -> tuple[np.ndarray, np.ndarray]:
    """
    生成一帧点云数据（多目标版本）。
    参数:
      target_positions: 各目标真实位置列表，长度 = 目标数量
    返回:
      points: (N, 3) float32
      labels: (N,)  int   0=杂波, 1/2/3=各目标
    """
    rng = np.random.default_rng()
    all_pts = []
    all_lbl = []

    for k, pos in enumerate(target_positions):
        t_pts = rng.normal(loc=pos, scale=TARGET_STD, size=(N_TARGET, 3)).astype(np.float32)
        all_pts.append(t_pts)
        all_lbl.append(np.full(N_TARGET, k + 1, dtype=int))  # 标签 1, 2, 3

    c_pts = rng.uniform(
        low=SCENE_BOUNDS[:, 0], high=SCENE_BOUNDS[:, 1], size=(N_CLUTTER, 3)
    ).astype(np.float32)
    all_pts.append(c_pts)
    all_lbl.append(np.zeros(N_CLUTTER, dtype=int))

    return np.vstack(all_pts), np.concatenate(all_lbl)


# ──────────────────────────────────────────────────────────────────────────────
# PCD 写入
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
    trajs = [
        LinearTrajectory(cfg["start"], cfg["direction"], SPEED)
        for cfg in TRAJECTORIES
    ]
    n_tgt = len(trajs)

    all_positions = [[] for _ in range(n_tgt)]   # [tgt_idx][frame_idx] = pos
    index_records = []

    print(f"开始生成 {NUM_FRAMES} 帧数据（{n_tgt} 个目标）...")
    for i in range(NUM_FRAMES):
        t = i * DT
        pos_list = [traj.position(t) for traj in trajs]

        points, labels = generate_frame(pos_list)

        fname = f"frame_{i:04d}.pcd"
        fpath = os.path.join(OUTPUT_DIR, fname)
        write_pcd(fpath, points)

        for k, pos in enumerate(pos_list):
            all_positions[k].append(pos.tolist())

        index_records.append({
            "frame": i,
            "time": round(t, 3),
            "file": fname,
            "drone_true_positions": [p.tolist() for p in pos_list],
            "n_points": len(points),
        })

        if (i + 1) % 50 == 0:
            print(f"  已生成 {i + 1}/{NUM_FRAMES} 帧")

    index_path = os.path.join(OUTPUT_DIR, "index.json")
    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(
            {"scenario": "三方向直线飞行", "num_frames": NUM_FRAMES,
             "dt": DT, "speed": SPEED,
             "targets": [c["name"] for c in TRAJECTORIES],
             "frames": index_records},
            f, ensure_ascii=False, indent=2
        )
    print(f"index.json 已写入: {index_path}")

    all_positions = [np.array(p) for p in all_positions]
    times = np.arange(NUM_FRAMES) * DT

    _plot_trajectory(all_positions)
    _plot_position_time(all_positions, times)
    print("分析图已保存。")


def _plot_trajectory(all_positions):
    fig = plt.figure(figsize=(11, 9))
    ax = fig.add_subplot(111, projection="3d")

    for k, (positions, cfg, color) in enumerate(zip(all_positions, TRAJECTORIES, TARGET_COLORS)):
        ax.plot(positions[:, 0], positions[:, 1], positions[:, 2],
                color=color, linewidth=2, label=cfg["name"])
        ax.scatter(*positions[0],  color=color, marker="o", s=60, zorder=5)
        ax.scatter(*positions[-1], color=color, marker="^", s=60, zorder=5)

    ax.set_xlim(0, 1000); ax.set_ylim(0, 1000); ax.set_zlim(0, 1000)
    ax.set_xlabel("X (m)"); ax.set_ylabel("Y (m)"); ax.set_zlabel("Z (m)")
    ax.set_title("三方向直线飞行 — 三维轨迹")
    ax.legend()
    plt.tight_layout()

    out = os.path.join(OUTPUT_DIR, "trajectory_analysis.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"trajectory_analysis.png -> {out}")


def _plot_position_time(all_positions, times):
    fig, axes = plt.subplots(3, 1, figsize=(12, 9), sharex=True)
    axis_labels = ["X (m)", "Y (m)", "Z (m)"]

    for k, (positions, cfg, color) in enumerate(zip(all_positions, TRAJECTORIES, TARGET_COLORS)):
        for ax_idx, ax in enumerate(axes):
            ax.plot(times, positions[:, ax_idx], color=color,
                    linewidth=1.5, label=cfg["name"])

    for ax_idx, ax in enumerate(axes):
        ax.set_ylabel(axis_labels[ax_idx])
        ax.grid(True, alpha=0.4)
        ax.legend(loc="upper left", fontsize=8)

    axes[-1].set_xlabel("时间 (s)")
    fig.suptitle("三方向直线飞行 — 位置-时间曲线")
    plt.tight_layout()

    out = os.path.join(OUTPUT_DIR, "position_time_curves.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"position_time_curves.png -> {out}")


if __name__ == "__main__":
    main()
