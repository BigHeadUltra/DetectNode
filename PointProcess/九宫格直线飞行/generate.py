"""
九宫格直线飞行场景 — 点云数据生成器
====================================
场景描述：9架无人机呈3×3九宫格编队，沿+X方向匀速直线飞行
          相邻轨迹间距：50m（Y和Z方向各3条，间隔 -50/0/+50）
空域范围：[0, 1000]³ m
帧数：150 帧，时间步长：0.5 s/帧，飞行速度：10 m/s
目标点数：20 pts/目标，杂波点数：500 pts/帧（每帧共680点）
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
NUM_FRAMES   = 150          # 总帧数
DT           = 0.5          # 时间步长 (s)
SPEED        = 10.0         # 飞行速度 (m/s)
N_TARGET     = 20           # 每个目标聚类的点数
N_CLUTTER    = 500          # 每帧杂波点数
TARGET_STD   = 0.4          # 目标点云高斯噪声标准差 (m)
GRID_SPACING = 50.0         # 九宫格相邻轨迹间距 (m)

SCENE_BOUNDS = np.array([[0, 1000], [0, 1000], [0, 1000]], dtype=float)

# 编队中心起点 + 飞行方向
GRID_CENTER_START = np.array([200.0, 500.0, 500.0])
FLIGHT_DIRECTION  = np.array([1.0, 0.0, 0.0])   # 沿 +X 飞行

# 九宫格 Y/Z 偏移量（相对于编队中心）
GRID_OFFSETS = [
    (-1, -1), (-1,  0), (-1,  1),
    ( 0, -1), ( 0,  0), ( 0,  1),
    ( 1, -1), ( 1,  0), ( 1,  1),
]

TARGET_NAMES = [
    "T1(左上)", "T2(左中)", "T3(左下)",
    "T4(中上)", "T5(中心)", "T6(中下)",
    "T7(右上)", "T8(右中)", "T9(右下)",
]

# 3×3 配色：每行一种色系
TARGET_COLORS = [
    "#e63946", "#f4845f", "#f7b267",   # 暖色行 (红/橙/黄)
    "#2a9d8f", "#264653", "#2b9348",   # 冷色行 (青/深蓝/绿)
    "#7209b7", "#560bad", "#480ca8",   # 紫调行
]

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
# 构建 9 条轨迹
# ──────────────────────────────────────────────────────────────────────────────
def build_trajectories() -> list[LinearTrajectory]:
    trajs = []
    unit_dir = FLIGHT_DIRECTION / np.linalg.norm(FLIGHT_DIRECTION)
    for row_idx, col_idx in GRID_OFFSETS:
        start = GRID_CENTER_START.copy()
        start[1] += row_idx * GRID_SPACING   # Y 偏移
        start[2] += col_idx * GRID_SPACING   # Z 偏移
        trajs.append(LinearTrajectory(start, unit_dir, SPEED))
    return trajs


# ──────────────────────────────────────────────────────────────────────────────
# 点云帧生成（多目标）
# ──────────────────────────────────────────────────────────────────────────────
def generate_frame(target_positions: list) -> tuple[np.ndarray, np.ndarray]:
    """
    生成一帧点云数据（多目标版本）。
    返回: (points, labels)
      - points: (N, 3) float32
      - labels: (N,)  int   0=杂波, 1~9=各目标
    """
    rng = np.random.default_rng()
    all_pts = []
    all_lbl = []

    for k, pos in enumerate(target_positions):
        t_pts = rng.normal(loc=pos, scale=TARGET_STD, size=(N_TARGET, 3)).astype(np.float32)
        all_pts.append(t_pts)
        all_lbl.append(np.full(N_TARGET, k + 1, dtype=int))

    c_pts = rng.uniform(
        low=SCENE_BOUNDS[:, 0], high=SCENE_BOUNDS[:, 1], size=(N_CLUTTER, 3)
    ).astype(np.float32)
    all_pts.append(c_pts)
    all_lbl.append(np.zeros(N_CLUTTER, dtype=int))

    return np.vstack(all_pts), np.concatenate(all_lbl)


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
    trajs = build_trajectories()
    n_tgt = len(trajs)

    # 打印编队信息
    print(f"九宫格编队参数:")
    print(f"  飞行速度: {SPEED} m/s  |  帧数: {NUM_FRAMES}  |  DT: {DT}s")
    print(f"  总飞行距离: {SPEED * (NUM_FRAMES - 1) * DT:.1f} m")
    print(f"  网格间距: {GRID_SPACING} m")
    for k, traj in enumerate(trajs):
        end = traj.position((NUM_FRAMES - 1) * DT)
        print(f"  {TARGET_NAMES[k]}: ({traj.start[0]:.0f},{traj.start[1]:.0f},{traj.start[2]:.0f}) "
              f"→ ({end[0]:.0f},{end[1]:.0f},{end[2]:.0f})")

    all_positions = [[] for _ in range(n_tgt)]
    index_records = []

    print(f"\n开始生成 {NUM_FRAMES} 帧数据（{n_tgt} 个目标）...")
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

    # 写入 index.json
    index_path = os.path.join(OUTPUT_DIR, "index.json")
    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(
            {"scenario": "九宫格直线飞行", "num_frames": NUM_FRAMES,
             "dt": DT, "speed": SPEED, "grid_spacing": GRID_SPACING,
             "targets": TARGET_NAMES, "frames": index_records},
            f, ensure_ascii=False, indent=2
        )
    print(f"index.json 已写入: {index_path}")

    all_positions = [np.array(p) for p in all_positions]
    times = np.arange(NUM_FRAMES) * DT

    _plot_trajectory(all_positions)
    _plot_position_time(all_positions, times)
    _plot_formation_front_view()
    print("分析图已保存。")


# ──────────────────────────────────────────────────────────────────────────────
# 可视化
# ──────────────────────────────────────────────────────────────────────────────
def _plot_trajectory(all_positions):
    """三维轨迹示意图（9 条平行直线）"""
    fig = plt.figure(figsize=(12, 9))
    ax = fig.add_subplot(111, projection="3d")

    for k, (positions, name, color) in enumerate(zip(all_positions, TARGET_NAMES, TARGET_COLORS)):
        ax.plot(positions[:, 0], positions[:, 1], positions[:, 2],
                color=color, linewidth=2, label=name)
        ax.scatter(*positions[0],  color=color, marker="o", s=50, zorder=5)
        ax.scatter(*positions[-1], color=color, marker="^", s=50, zorder=5)

    ax.set_xlim(0, 1000); ax.set_ylim(0, 1000); ax.set_zlim(0, 1000)
    ax.set_xlabel("X (m)"); ax.set_ylabel("Y (m)"); ax.set_zlabel("Z (m)")
    ax.set_title("九宫格直线飞行 — 三维轨迹")
    ax.legend(fontsize=7, loc="upper left")
    plt.tight_layout()

    out = os.path.join(OUTPUT_DIR, "trajectory_analysis.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"trajectory_analysis.png -> {out}")


def _plot_position_time(all_positions, times):
    """XYZ 分量随时间变化曲线（9 条轨迹叠加）"""
    fig, axes = plt.subplots(3, 1, figsize=(14, 10), sharex=True)
    axis_labels = ["X (m)", "Y (m)", "Z (m)"]

    for positions, name, color in zip(all_positions, TARGET_NAMES, TARGET_COLORS):
        for ax_idx, ax in enumerate(axes):
            ax.plot(times, positions[:, ax_idx], color=color,
                    linewidth=1.2, alpha=0.85, label=name)

    for ax_idx, ax in enumerate(axes):
        ax.set_ylabel(axis_labels[ax_idx])
        ax.grid(True, alpha=0.4)
        ax.legend(loc="upper left", fontsize=6, ncol=3)

    axes[-1].set_xlabel("时间 (s)")
    fig.suptitle("九宫格直线飞行 — 位置-时间曲线")
    plt.tight_layout()

    out = os.path.join(OUTPUT_DIR, "position_time_curves.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"position_time_curves.png -> {out}")


def _plot_formation_front_view():
    """前视图：展示九宫格编队截面（YZ平面）"""
    fig, ax = plt.subplots(figsize=(8, 8))

    for k, (name, color) in enumerate(zip(TARGET_NAMES, TARGET_COLORS)):
        row_idx, col_idx = GRID_OFFSETS[k]
        y = 500 + row_idx * GRID_SPACING
        z = 500 + col_idx * GRID_SPACING
        ax.scatter(y, z, color=color, s=200, zorder=5, edgecolors="black", linewidth=0.8)
        ax.annotate(name, (y, z), textcoords="offset points", xytext=(0, 12),
                    ha="center", fontsize=8)

    # 标注间距
    ax.annotate("", xy=(450, 460), xytext=(500, 460),
                arrowprops=dict(arrowstyle="<->", color="gray"))
    ax.text(475, 455, "50m", ha="center", fontsize=8, color="gray")
    ax.annotate("", xy=(555, 450), xytext=(555, 500),
                arrowprops=dict(arrowstyle="<->", color="gray"))
    ax.text(565, 475, "50m", ha="center", fontsize=8, color="gray")

    ax.set_xlim(380, 620); ax.set_ylim(380, 620)
    ax.set_xlabel("Y (m)"); ax.set_ylabel("Z (m)")
    ax.set_title("九宫格编队 — 前视截面图 (X 方向飞行)")
    ax.set_aspect("equal")
    ax.grid(True, alpha=0.3)
    plt.tight_layout()

    out = os.path.join(OUTPUT_DIR, "formation_front_view.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"formation_front_view.png -> {out}")


if __name__ == "__main__":
    main()
