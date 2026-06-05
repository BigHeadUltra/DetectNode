"""
Main模块 - 主流程编排层

负责串联Cluster、TrackLifeMng、TrackRpt模块，实现完整的数据链路：
点云接收 → 聚类 → 航迹管理 → 航迹上报
"""
