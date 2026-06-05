"""
三圆周运动场景 — 点云数据生成器
==================================
场景描述：三架无人机分别做圆周/椭圆运动，高度层分离
  目标1：水平圆周，Z=300m，R=53m，ω=0.09434 rad/s (~5 m/s)
  目标2：水平椭圆（X主轴），Z=500m，a=70m，b=35m，ω=0.09472 rad/s
  目标3：水平椭圆（Y主轴），Z=700m，a=70m，b=35m，ω=0.09472 rad/s
每帧包含 3 个目标聚类 + 500 杂波，共 560 点
空域范围：[0, 1000]³ m
帧数：200 帧，时间步长：0.5 s/帧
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
N_TARGET     = 20
N_CLUTTER    = 500
TARGET_STD   = 0.4

SCENE_BOUNDS = np.array([[0, 1000], [0, 1000], [0, 1000]], dtype=float)

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ──────────────────────────────────────────────────────────────────────────────
# 轨迹类
# ──────────────────────────────────────────────────────────────────────────────
class CircularTrajectory:
    """
    水平圆周轨迹（Z=const）
    position(t) = center + [R*cos(ω*t + φ₀), R*sin(ω*t + φ₀), 0]
    """
    def __init__(self, center, radius: float, angular_speed: float, start_angle: float = 0.0):
        self.center        = np.asarray(center, dtype=float)
        self.radius        = radius
        self.angular_speed = angular_speed
        self.start_angle   = start_angle

    def position(self, t: float) -> np.ndarray:
        angle = self.angular_speed * t + self.start_angle
        offset = np.array([
            self.radius * np.cos(angle),
            self.radius * np.sin(angle),
            0.0
        ])
        return self.center + offset


class EllipticalTrajectory:
    """
    水平椭圆轨迹（Z=const）
    major_axis='x': 长轴沿 X，position = center + [a*cos(θ), b*sin(θ), 0]
    major_axis='y': 长轴沿 Y，position = center + [b*cos(θ), a*sin(θ), 0]
    其中 θ = angular_speed * t + start_angle
    """
    def __init__(self, center, semi_major: float, semi_minor: float,
                 major_axis: str = "x", angular_speed: float = 0.1,
                 start_angle: float = 0.0):
        assert major_axis in ("x", "y"), "major_axis 必须为 'x' 或 'y'"
        self.center        = np.asarray(center, dtype=float)
        self.semi_major    = semi_major
        self.semi_minor    = semi_minor
        self.major_axis    = major_axis
        self.angular_speed = angular_speed
        self.start_angle   = start_angle

    def position(self, t: float) -> np.ndarray:
        theta = self.angular_speed * t + self.start_angle
        if self.major_axis == "x":
            dx = self.semi_major * np.cos(theta)
            dy = self.semi_minor * np.sin(theta)
        else:  # 'y'
            dx = self.semi_minor * np.cos(theta)
            dy = self.semi_major * np.sin(theta)
        return self.center + np.array([dx, dy, 0.0])


# ──────────────────────────────────────────────────────────────────────────────
# 三条轨迹配置
# ──────────────────────────────────────────────────────────────────────────────
def build_trajectories():
    t1 = CircularTrajectory(
        center=[500.0, 500.0, 300.0],
        radius=53.0,
        angular_speed=5.0 / 53.0,   # ω = v/R ≈ 0.09434 rad/s
        start_angle=0.0
    )
    t2 = EllipticalTrajectory(
        center=[500.0, 500.0, 500.0],
        semi_major=70.0,
        semi_minor=35.0,
        major_axis="x",
        angular_speed=0.09472,
        start_angle=0.0
    )
    t3 = EllipticalTrajectory(
        center=[500.0, 500.0, 700.0],
        semi_major=70.0,
        semi_minor=35.0,
        major_axis="y",
        angular_speed=0.09472,
        start_angle=np.pi / 4
    )
    names = ["目标1(圆周Z300)", "目标2(H椭圆Z500)", "目标3(V椭圆Z700)"]
    return [t1, t2, t3], names


TARGET_COLORS = ["tab:red", "tab:blue", "tab:green"]

# ──────────────────────────────────────────────────────────────────────────────
# 点云帧生成（多目标）
# ──────────────────────────────────────────────────────────────────────────────
def generate_frame(target_positions: list) -> tuple[np.ndarray, np.ndarray]:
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
    trajs, traj_names = build_trajectories()
    n_tgt = len(trajs)

    all_positions = [[] for _ in range(n_tgt)]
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
            {"scenario": "三圆周运动", "num_frames": NUM_FRAMES,
             "dt": DT, "targets": traj_names, "frames": index_records},
            f, ensure_ascii=False, indent=2
        )
    print(f"index.json 已写入: {index_path}")

    all_positions = [np.array(p) for p in all_positions]
    times = np.arange(NUM_FRAMES) * DT

    _plot_trajectory(all_positions, traj_names)
    _plot_position_time(all_positions, traj_names, times)
    print("分析图已保存。")


def _plot_trajectory(all_positions, names):
    fig = plt.figure(figsize=(11, 9))
    ax = fig.add_subplot(111, projection="3d")

    for positions, name, color in zip(all_positions, names, TARGET_COLORS):
        ax.plot(positions[:, 0], positions[:, 1], positions[:, 2],
                color=color, linewidth=2, label=name)
        ax.scatter(*positions[0],  color=color, marker="o", s=60, zorder=5)
        ax.scatter(*positions[-1], color=color, marker="^", s=60, zorder=5)

    ax.set_xlim(0, 1000); ax.set_ylim(0, 1000); ax.set_zlim(0, 1000)
    ax.set_xlabel("X (m)"); ax.set_ylabel("Y (m)"); ax.set_zlabel("Z (m)")
    ax.set_title("三圆周运动 — 三维轨迹")
    ax.legend()
    plt.tight_layout()

    out = os.path.join(OUTPUT_DIR, "trajectory_analysis.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"trajectory_analysis.png -> {out}")


def _plot_position_time(all_positions, names, times):
    fig, axes = plt.subplots(3, 1, figsize=(12, 9), sharex=True)
    axis_labels = ["X (m)", "Y (m)", "Z (m)"]

    for positions, name, color in zip(all_positions, names, TARGET_COLORS):
        for ax_idx, ax in enumerate(axes):
            ax.plot(times, positions[:, ax_idx], color=color,
                    linewidth=1.5, label=name)

    for ax_idx, ax in enumerate(axes):
        ax.set_ylabel(axis_labels[ax_idx])
        ax.grid(True, alpha=0.4)
        ax.legend(loc="upper right", fontsize=8)

    axes[-1].set_xlabel("时间 (s)")
    fig.suptitle("三圆周运动 — 位置-时间曲线")
    plt.tight_layout()

    out = os.path.join(OUTPUT_DIR, "position_time_curves.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"position_time_curves.png -> {out}")


if __name__ == "__main__":
    main()
