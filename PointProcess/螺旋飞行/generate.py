"""
螺旋飞行场景 — 点云数据生成器
================================
场景描述：单架无人机以 (500,500) 为圆心做顺时针螺旋上升运动
          半径 300m，从 Z=100m 爬升到 Z=800m，速度 10 m/s
          完成 1.5 圈旋转
空域范围：[0, 1000]³ m
帧数：272 帧（自动计算），时间步长：0.5 s/帧
目标点数：20 pts/目标，杂波点数：500 pts/帧（每帧共520点）
输出目录：output/

参数推导（1.5 圈螺旋）：
  约束方程：
    R²ω² + v_z² = v² = 100      (总速度 = 10 m/s)
    ω · t_total = 3π             (1.5 圈 = 3π 弧度)
    v_z · t_total = 700          (高度变化 700m)
  求解：
    t_total = sqrt((9π²R² + 490000) / 100) ≈ 135.9s
    ω = 3π / t_total ≈ 0.0691 rad/s
    v_z = 700 / t_total ≈ 5.10 m/s
    NUM_FRAMES = ceil(t_total / DT) = 272
"""

import os
import json
import math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401

# ──────────────────────────────────────────────────────────────────────────────
# 全局参数
# ──────────────────────────────────────────────────────────────────────────────
DT           = 0.5          # 时间步长 (s)
SPEED        = 10.0         # 飞行速度 (m/s)
N_TARGET     = 20           # 每个目标聚类的点数
N_CLUTTER    = 500          # 每帧杂波点数
TARGET_STD   = 0.4          # 目标点云高斯噪声标准差 (m)

SCENE_BOUNDS = np.array([[0, 1000], [0, 1000], [0, 1000]], dtype=float)

# 螺旋轨迹参数
CENTER_XY    = np.array([500.0, 500.0])   # 圆心 (X, Y)
RADIUS       = 300.0                      # 螺旋半径 (m)
Z_START      = 100.0                      # 起始高度 (m)
Z_END        = 800.0                      # 终止高度 (m)
N_ROTATIONS  = 1.5                        # 旋转圈数

# 自动计算轨迹参数
DELTA_Z      = Z_END - Z_START            # 高度变化 700m
TOTAL_ANGLE  = N_ROTATIONS * 2 * math.pi  # 总旋转角度 (rad)

# 求解 t_total:  R²(3π/t)² + (700/t)² = 100
# => t² = (9π²R² + 490000) / 100
T_TOTAL      = math.sqrt((TOTAL_ANGLE**2 * RADIUS**2 + DELTA_Z**2) / SPEED**2)
OMEGA        = TOTAL_ANGLE / T_TOTAL      # 角速度 (rad/s)
V_Z          = DELTA_Z / T_TOTAL          # 垂直速度 (m/s)
NUM_FRAMES   = math.ceil(T_TOTAL / DT)    # 帧数 (向上取整)

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)


# ──────────────────────────────────────────────────────────────────────────────
# 轨迹类
# ──────────────────────────────────────────────────────────────────────────────
class HelicalTrajectory:
    """
    顺时针螺旋上升轨迹（从上方俯视为顺时针）
    position(t) = [cx + R*cos(ωt), cy - R*sin(ωt), z_start + v_z*t]
    起点在 +X 方向：(cx+R, cy, z_start)
    """
    def __init__(self, center_xy, radius, omega, z_start, v_z):
        self.center_xy = np.asarray(center_xy, dtype=float)
        self.radius    = radius
        self.omega     = omega    # 角速度 (rad/s)
        self.z_start   = z_start
        self.v_z       = v_z      # 垂直速度 (m/s)

    def position(self, t: float) -> np.ndarray:
        angle = self.omega * t
        x = self.center_xy[0] + self.radius * np.cos(angle)
        y = self.center_xy[1] - self.radius * np.sin(angle)  # -sin → 顺时针
        z = self.z_start + self.v_z * t
        return np.array([x, y, z])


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
    traj = HelicalTrajectory(CENTER_XY, RADIUS, OMEGA, Z_START, V_Z)

    # 打印参数
    print(f"螺旋飞行参数:")
    print(f"  圆心: ({CENTER_XY[0]:.0f}, {CENTER_XY[1]:.0f})")
    print(f"  半径: {RADIUS:.0f} m")
    print(f"  高度: {Z_START:.0f} → {Z_END:.0f} m (Δh={DELTA_Z:.0f} m)")
    print(f"  旋转: {N_ROTATIONS} 圈 (顺时针)")
    print(f"  角速度: ω = {OMEGA:.4f} rad/s")
    print(f"  垂直速度: v_z = {V_Z:.2f} m/s")
    print(f"  水平速度: v_xy = {RADIUS * OMEGA:.2f} m/s")
    v_check = math.sqrt((RADIUS * OMEGA)**2 + V_Z**2)
    print(f"  速度验证: sqrt(v_xy²+v_z²) = {v_check:.3f} m/s (目标 {SPEED})")
    print(f"  总时间: {T_TOTAL:.2f} s")
    print(f"  帧数: {NUM_FRAMES} 帧 (DT={DT}s)")

    start_pos = traj.position(0)
    end_pos = traj.position(T_TOTAL)
    print(f"  起点: ({start_pos[0]:.1f}, {start_pos[1]:.1f}, {start_pos[2]:.1f})")
    print(f"  终点: ({end_pos[0]:.1f}, {end_pos[1]:.1f}, {end_pos[2]:.1f})")

    positions = []
    index_records = []

    print(f"\n开始生成 {NUM_FRAMES} 帧数据 ...")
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
            {"scenario": "螺旋飞行", "num_frames": NUM_FRAMES,
             "dt": DT, "speed": SPEED, "radius": RADIUS,
             "z_range": [Z_START, Z_END], "n_rotations": N_ROTATIONS,
             "frames": index_records},
            f, ensure_ascii=False, indent=2
        )
    print(f"index.json 已写入: {index_path}")

    positions = np.array(positions)
    times = np.arange(NUM_FRAMES) * DT

    _plot_trajectory(positions)
    _plot_position_time(positions, times)
    _plot_top_view(positions)
    print("分析图已保存。")


# ──────────────────────────────────────────────────────────────────────────────
# 可视化
# ──────────────────────────────────────────────────────────────────────────────
def _plot_trajectory(positions: np.ndarray):
    """三维螺旋轨迹示意图"""
    fig = plt.figure(figsize=(10, 10))
    ax = fig.add_subplot(111, projection="3d")

    # 绘制螺旋轨迹，颜色随高度变化
    n = len(positions)
    colors = plt.cm.viridis(np.linspace(0, 1, n))
    for i in range(n - 1):
        ax.plot(positions[i:i+2, 0], positions[i:i+2, 1], positions[i:i+2, 2],
                color=colors[i], linewidth=2)

    ax.scatter(*positions[0], color="green", s=100, zorder=5, label="起点 (Z=100m)",
               edgecolors="black", linewidth=0.8)
    ax.scatter(*positions[-1], color="red", s=100, zorder=5, label="终点 (Z=800m)",
               edgecolors="black", linewidth=0.8)

    # 绘制圆心轴线（虚线）
    ax.plot([500, 500], [500, 500], [50, 850], "k--", alpha=0.3, linewidth=1, label="旋转轴")

    ax.set_xlim(0, 1000); ax.set_ylim(0, 1000); ax.set_zlim(0, 1000)
    ax.set_xlabel("X (m)"); ax.set_ylabel("Y (m)"); ax.set_zlabel("Z (m)")
    ax.set_title(f"螺旋飞行 — 三维轨迹 ({N_ROTATIONS}圈, R={RADIUS:.0f}m)")
    ax.legend(loc="upper left")
    plt.tight_layout()

    out = os.path.join(OUTPUT_DIR, "trajectory_analysis.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"trajectory_analysis.png -> {out}")


def _plot_position_time(positions: np.ndarray, times: np.ndarray):
    """XYZ 分量 + 半径随时间变化曲线"""
    fig, axes = plt.subplots(4, 1, figsize=(12, 12), sharex=True)
    labels_ax = ["X (m)", "Y (m)", "Z (m)", "R_xy (m)"]
    colors    = ["tab:blue", "tab:orange", "tab:green", "tab:purple"]

    # 计算水平距离 (距圆心)
    r_xy = np.sqrt((positions[:, 0] - 500)**2 + (positions[:, 1] - 500)**2)

    data = [positions[:, 0], positions[:, 1], positions[:, 2], r_xy]

    for idx, (label, color, d) in enumerate(zip(labels_ax, colors, data)):
        axes[idx].plot(times, d, color=color, linewidth=1.5)
        axes[idx].set_ylabel(label)
        axes[idx].grid(True, alpha=0.4)
        if label == "R_xy (m)":
            axes[idx].axhline(RADIUS, color="red", linestyle="--", alpha=0.5,
                              label=f"R={RADIUS:.0f}m")
            axes[idx].legend()

    axes[-1].set_xlabel("时间 (s)")
    fig.suptitle("螺旋飞行 — 位置-时间曲线")
    plt.tight_layout()

    out = os.path.join(OUTPUT_DIR, "position_time_curves.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"position_time_curves.png -> {out}")


def _plot_top_view(positions: np.ndarray):
    """俯视图：XY 平面投影（顺时针螺旋）"""
    fig, ax = plt.subplots(figsize=(9, 9))

    n = len(positions)
    colors = plt.cm.viridis(np.linspace(0, 1, n))
    ax.scatter(positions[:, 0], positions[:, 1], c=colors, s=2, alpha=0.8)

    # 标注起点和终点
    ax.scatter(*positions[0, :2], color="green", s=120, zorder=5,
               label="起点", edgecolors="black", linewidth=0.8, marker="o")
    ax.scatter(*positions[-1, :2], color="red", s=120, zorder=5,
               label="终点", edgecolors="black", linewidth=0.8, marker="s")

    # 圆心
    ax.scatter(500, 500, color="black", s=80, zorder=5, marker="x",
               linewidth=2, label="圆心 (500,500)")

    # 参考圆
    theta = np.linspace(0, 2 * np.pi, 100)
    ax.plot(500 + RADIUS * np.cos(theta), 500 + RADIUS * np.sin(theta),
            "gray", linestyle="--", alpha=0.4, linewidth=1, label=f"R={RADIUS:.0f}m")

    # 顺时针方向箭头（在起点附近）
    ax.annotate("", xy=(780, 460), xytext=(800, 500),
                arrowprops=dict(arrowstyle="->", color="blue", lw=2))
    ax.text(790, 440, "顺时针", fontsize=10, color="blue")

    ax.set_xlim(100, 900); ax.set_ylim(100, 900)
    ax.set_xlabel("X (m)"); ax.set_ylabel("Y (m)")
    ax.set_title(f"螺旋飞行 — 俯视图 ({N_ROTATIONS}圈顺时针)")
    ax.set_aspect("equal")
    ax.legend(loc="upper left")
    ax.grid(True, alpha=0.3)
    plt.tight_layout()

    out = os.path.join(OUTPUT_DIR, "top_view.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"top_view.png -> {out}")


if __name__ == "__main__":
    main()
