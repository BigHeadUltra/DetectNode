"""
MAIN模块链路测试

使用三方向直线飞行的前100帧数据验证MAIN链路的正确性。
预期：3条轨迹 × (100 - 8)帧 = 276条CSV记录
"""

import os
import sys
import csv
import numpy as np
import pytest
from collections import defaultdict

# 添加项目根目录到路径
# 使用绝对路径确保pytest运行时也能正确导入
PROJECT_ROOT = r"e:\MyProject\DetectNode"
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# 添加UI目录到路径（确保能找到cluster_binding和track_binding）
UI_DIR = os.path.join(PROJECT_ROOT, 'UI')
if UI_DIR not in sys.path:
    sys.path.insert(0, UI_DIR)

# 调试信息：打印路径
print(f"[DEBUG] PROJECT_ROOT: {PROJECT_ROOT}")
print(f"[DEBUG] sys.path first 5: {sys.path[:5]}")

# 导入MAIN模块
# 注意：由于pytest会把TEST/Main当作'Main'包，
# 需要直接导入mainprocess模块
import importlib.util
mainprocess_path = os.path.join(PROJECT_ROOT, 'Main', 'mainprocess.py')
spec = importlib.util.spec_from_file_location("mainprocess", mainprocess_path)
mainprocess_module = importlib.util.module_from_spec(spec)
sys.modules["mainprocess"] = mainprocess_module
spec.loader.exec_module(mainprocess_module)
DetectMainProcess = mainprocess_module.DetectMainProcess

# 测试数据路径
TEST_DATA_DIR = os.path.join(PROJECT_ROOT, 'PointProcess', '三方向直线飞行', 'output')
OUTPUT_DIR = os.path.join(PROJECT_ROOT, 'trackRptResult')

# 关键参数
MIN_HITS_REPORT = 8  # 航迹需要8帧才开始上报
NUM_TEST_FRAMES = 100  # 测试帧数
EXPECTED_TRACKS = 3  # 预期轨迹数量
EXPECTED_FRAMES_PER_TRACK = NUM_TEST_FRAMES - MIN_HITS_REPORT  # 每条轨迹预期帧数
EXPECTED_TOTAL_RECORDS = EXPECTED_TRACKS * EXPECTED_FRAMES_PER_TRACK  # 预期总记录数
# 允许的误差范围（由于边界条件，实际记录数可能略有差异）
RECORD_COUNT_TOLERANCE = 10  # 允许±10条记录的误差


def read_pcd_file(filepath: str) -> np.ndarray:
    """
    读取PCD文件，返回点云数据 (N, 3)

    Args:
        filepath: PCD文件路径

    Returns:
        numpy数组，形状为(N, 3)，float64类型
    """
    points = []
    data_section = False

    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line.startswith('DATA'):
                data_section = True
                continue
            if data_section and line:
                parts = line.split()
                if len(parts) >= 3:
                    try:
                        x, y, z = float(parts[0]), float(parts[1]), float(parts[2])
                        points.append([x, y, z])
                    except ValueError:
                        continue

    return np.array(points, dtype=np.float64)


def find_latest_csv(output_dir: str) -> str:
    """
    查找最新的CSV文件

    Args:
        output_dir: 输出目录

    Returns:
        最新CSV文件的完整路径
    """
    csv_files = []
    if os.path.exists(output_dir):
        for f in os.listdir(output_dir):
            if f.endswith('_tracks.csv'):
                csv_files.append(os.path.join(output_dir, f))

    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {output_dir}")

    # 按修改时间排序，返回最新的
    csv_files.sort(key=lambda x: os.path.getmtime(x), reverse=True)
    return csv_files[0]


def read_csv_records(csv_path: str) -> list:
    """
    读取CSV文件的所有记录

    Args:
        csv_path: CSV文件路径

    Returns:
        记录列表，每条记录是字典
    """
    records = []
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            records.append(row)
    return records


class TestMainPipeline:
    """MAIN模块链路测试"""

    @pytest.fixture(autouse=True)
    def setup(self, tmp_path):
        """测试前准备"""
        # 检查测试数据是否存在
        if not os.path.exists(TEST_DATA_DIR):
            pytest.skip(f"Test data directory not found: {TEST_DATA_DIR}")

        # 检查PCD文件数量
        pcd_files = [f for f in os.listdir(TEST_DATA_DIR) if f.endswith('.pcd')]
        if len(pcd_files) < NUM_TEST_FRAMES:
            pytest.skip(f"Not enough PCD files: {len(pcd_files)} < {NUM_TEST_FRAMES}")

        # 使用临时目录作为输出（完全隔离，不污染真实数据）
        self.output_dir = str(tmp_path / 'output')
        os.makedirs(self.output_dir, exist_ok=True)
        
        # 验证隔离性
        print(f"\n[TEST] 使用隔离的临时目录: {self.output_dir}")
        print(f"[TEST] 真实数据目录: {TEST_DATA_DIR}")
        print(f"[TEST] 真实输出目录: {OUTPUT_DIR}")

        # 存储PCD文件路径（按顺序）
        self.pcd_files = []
        for i in range(NUM_TEST_FRAMES):
            filepath = os.path.join(TEST_DATA_DIR, f'frame_{i:04d}.pcd')
            if os.path.exists(filepath):
                self.pcd_files.append(filepath)
            else:
                break

        self.csv_path = os.path.join(self.output_dir, 'test_tracks.csv')

    def _run_pipeline(self):
        """
        运行MAIN流程，处理所有帧

        Returns:
            DetectMainProcess实例
        """
        # DetectMainProcess已在模块级别导入
        
        # 创建MAIN流程实例
        main_process = DetectMainProcess(
            eps=2.0,
            min_pts=5,
            csv_output_dir=self.output_dir,
            ui_callback=None
        )

        # 初始化
        success = main_process.initialize()
        assert success, "DetectMainProcess initialization failed"

        # 处理每一帧
        for i, pcd_file in enumerate(self.pcd_files):
            # 读取点云
            points = read_pcd_file(pcd_file)

            # 计算时间戳（模拟0.5秒间隔）
            timestamp = i * 0.5

            # 处理帧
            result = main_process.process_frame(points, timestamp)
            assert result['success'], f"Frame {i} processing failed: {result.get('error')}"

        # 关闭MAIN流程
        main_process.shutdown()

        return main_process

    def test_csv_record_count(self):
        """验证100帧数据的CSV记录数"""
        # 运行MAIN流程
        self._run_pipeline()

        # 查找生成的CSV文件
        csv_path = find_latest_csv(self.output_dir)

        # 读取CSV记录
        records = read_csv_records(csv_path)

        # 验证记录数（允许一定的误差范围）
        actual_count = len(records)
        min_expected = EXPECTED_TOTAL_RECORDS - RECORD_COUNT_TOLERANCE
        max_expected = EXPECTED_TOTAL_RECORDS + RECORD_COUNT_TOLERANCE
        assert min_expected <= actual_count <= max_expected, \
            f"Expected {EXPECTED_TOTAL_RECORDS} ± {RECORD_COUNT_TOLERANCE} records, got {actual_count}"

    def test_track_ids(self):
        """验证轨迹ID数量"""
        # 运行MAIN流程
        self._run_pipeline()

        # 查找生成的CSV文件
        csv_path = find_latest_csv(self.output_dir)

        # 读取CSV记录
        records = read_csv_records(csv_path)

        # 提取所有唯一的track_id
        track_ids = set()
        for record in records:
            track_ids.add(int(record['TrackID']))

        # 验证轨迹数量
        actual_tracks = len(track_ids)
        assert actual_tracks == EXPECTED_TRACKS, \
            f"Expected {EXPECTED_TRACKS} tracks, got {actual_tracks}: {track_ids}"

    def test_frame_index_continuity(self):
        """验证每条轨迹的frame_index连续性"""
        # 运行MAIN流程
        self._run_pipeline()

        # 查找生成的CSV文件
        csv_path = find_latest_csv(self.output_dir)

        # 读取CSV记录
        records = read_csv_records(csv_path)

        # 按track_id分组
        track_records = defaultdict(list)
        for record in records:
            track_id = int(record['TrackID'])
            frame_index = int(record['FrameIndex'])
            track_records[track_id].append(frame_index)

        # 验证每条轨迹的frame_index连续性
        for track_id, frame_indices in track_records.items():
            # 排序
            frame_indices.sort()

            # 验证从MIN_HITS_REPORT开始（航迹需要8帧才开始上报）
            assert frame_indices[0] == MIN_HITS_REPORT, \
                f"Track {track_id}: first frame_index should be {MIN_HITS_REPORT}, got {frame_indices[0]}"

            # 验证连续性
            for i in range(1, len(frame_indices)):
                expected = frame_indices[i-1] + 1
                actual = frame_indices[i]
                assert actual == expected, \
                    f"Track {track_id}: frame_index discontinuity at position {i}, " \
                    f"expected {expected}, got {actual}"

            # 验证帧数（允许一定的误差范围）
            min_frames = EXPECTED_FRAMES_PER_TRACK - RECORD_COUNT_TOLERANCE // EXPECTED_TRACKS
            max_frames = EXPECTED_FRAMES_PER_TRACK + RECORD_COUNT_TOLERANCE // EXPECTED_TRACKS
            actual_frames = len(frame_indices)
            assert min_frames <= actual_frames <= max_frames, \
                f"Track {track_id}: expected {EXPECTED_FRAMES_PER_TRACK} ± {RECORD_COUNT_TOLERANCE // EXPECTED_TRACKS} frames, got {actual_frames}"

    def test_csv_format(self):
        """验证CSV格式"""
        # 运行MAIN流程
        self._run_pipeline()

        # 查找生成的CSV文件
        csv_path = find_latest_csv(self.output_dir)

        # 读取文件头
        with open(csv_path, 'r', encoding='utf-8') as f:
            header_line = f.readline().strip()

        # 验证表头
        expected_header = "TrackID,FrameIndex,Timestamp_ms,X,Y,Z"
        assert header_line == expected_header, \
            f"Expected header: '{expected_header}', got: '{header_line}'"

        # 验证逗号分隔
        header_fields = header_line.split(',')
        assert len(header_fields) == 6, \
            f"Expected 6 fields, got {len(header_fields)}"

        # 验证字段名称
        expected_fields = ['TrackID', 'FrameIndex', 'Timestamp_ms', 'X', 'Y', 'Z']
        for i, (expected, actual) in enumerate(zip(expected_fields, header_fields)):
            assert actual == expected, \
                f"Field {i}: expected '{expected}', got '{actual}'"

    def test_csv_data_types(self):
        """验证CSV数据类型"""
        # 运行MAIN流程
        self._run_pipeline()

        # 查找生成的CSV文件
        csv_path = find_latest_csv(self.output_dir)

        # 读取CSV记录
        records = read_csv_records(csv_path)

        # 验证数据类型
        for i, record in enumerate(records[:10]):  # 只检查前10条
            # TrackID应该是整数
            track_id = int(record['TrackID'])
            assert track_id > 0, f"Record {i}: TrackID should be positive, got {track_id}"

            # FrameIndex应该是整数
            frame_index = int(record['FrameIndex'])
            assert frame_index > 0, f"Record {i}: FrameIndex should be positive, got {frame_index}"

            # Timestamp_ms应该是整数
            timestamp_ms = int(record['Timestamp_ms'])
            assert timestamp_ms >= 0, f"Record {i}: Timestamp_ms should be non-negative, got {timestamp_ms}"

            # X, Y, Z应该是浮点数
            x = float(record['X'])
            y = float(record['Y'])
            z = float(record['Z'])
            # 不检查具体值，只验证能转换为浮点数

    def test_timestamp_sequence(self):
        """验证时间戳序列"""
        # 运行MAIN流程
        self._run_pipeline()

        # 查找生成的CSV文件
        csv_path = find_latest_csv(self.output_dir)

        # 读取CSV记录
        records = read_csv_records(csv_path)

        # 按track_id分组
        track_records = defaultdict(list)
        for record in records:
            track_id = int(record['TrackID'])
            timestamp_ms = int(record['Timestamp_ms'])
            track_records[track_id].append(timestamp_ms)

        # 验证每条轨迹的时间戳递增
        for track_id, timestamps in track_records.items():
            for i in range(1, len(timestamps)):
                assert timestamps[i] > timestamps[i-1], \
                    f"Track {track_id}: timestamp should be increasing, " \
                    f"got {timestamps[i-1]} -> {timestamps[i]}"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
