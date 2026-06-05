/**
 * @file track_binding.cpp
 * @brief TrackLifeMng和TrackRpt模块的pybind11绑定
 *
 * 暴露TrackManager、ReportManager、ReportData、TrackState给Python
 * 使Python能够管理航迹生命周期并接收上报回调
 */

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <pybind11/functional.h>
#include <pybind11/numpy.h>

#include "TrackManager.h"
#include "ReportManager.h"
#include "DetectConfig.h"

namespace py = pybind11;

/**
 * @brief 将numpy数组转换为std::vector<Point3D>
 * @param arr numpy数组，形状为(N, 3)，必须是float64且C-contiguous
 * @return Point3D向量
 */
static std::vector<Point3D> ndarray_to_points(py::array_t<double> arr) {
    // 防御性编程：检查数组是否为C-contiguous
    if (!(arr.flags() & py::array::c_style)) {
        throw std::runtime_error("Expected C-contiguous numpy array");
    }
    
    auto buf = arr.request();

    // 验证形状：必须是 (N, 3)
    if (buf.ndim != 2 || buf.shape[1] != 3) {
        throw std::runtime_error("Expected numpy array of shape (N, 3)");
    }

    size_t n = buf.shape[0];
    const double* ptr = static_cast<const double*>(buf.ptr);

    // 转换为C++向量
    std::vector<Point3D> points(n);
    for (size_t i = 0; i < n; ++i) {
        points[i].x = ptr[i * 3 + 0];
        points[i].y = ptr[i * 3 + 1];
        points[i].z = ptr[i * 3 + 2];
    }
    return points;
}

PYBIND11_MODULE(track_binding, m) {
    m.doc() = "C++ Track Management and Reporting binding\n\n"
              "Provides TrackManager for track lifecycle management\n"
              "and ReportManager for data persistence and UI callbacks.";

    // ===== 绑定 ReportData 结构体 =====
    py::class_<ReportData>(m, "ReportData")
        .def(py::init<>())
        .def_readwrite("track_id", &ReportData::track_id)
        .def_readwrite("frame_index", &ReportData::frame_index)
        .def_readwrite("timestamp_ms", &ReportData::timestamp_ms)
        .def_readwrite("x", &ReportData::x)
        .def_readwrite("y", &ReportData::y)
        .def_readwrite("z", &ReportData::z)
        .def("__repr__", [](const ReportData& d) {
            return "<ReportData track_id=" + std::to_string(d.track_id) +
                   " frame_index=" + std::to_string(d.frame_index) +
                   " (" + std::to_string(d.x) + ", " +
                   std::to_string(d.y) + ", " +
                   std::to_string(d.z) + ")>";
        });

    // ===== 绑定 TrackState 枚举 =====
    py::enum_<TrackState>(m, "TrackState")
        .value("TENT", TrackState::TENT)
        .value("CONF", TrackState::CONF)
        .value("REP", TrackState::REP)
        .value("COAST", TrackState::COAST)
        .value("TERM", TrackState::TERM);

    // ===== 绑定 ReportManager =====
    py::class_<ReportManager, std::shared_ptr<ReportManager>>(m, "ReportManager")
        .def(py::init<const std::string&>(),
             py::arg("csv_file_path"),
             "Create ReportManager with CSV output path.\n\n"
             "Args:\n"
             "    csv_file_path: Path to CSV file for persistence")
        .def_static("generate_dated_filename", &ReportManager::generateDatedFilename,
             py::arg("base_name"),
             "Generate a dated filename.\n\n"
             "Args:\n"
             "    base_name: Base filename (e.g., 'tracks.csv')\n\n"
             "Returns:\n"
             "    Filename with date prefix (e.g., '2026-05-31_tracks.csv')")
        .def("set_ui_callback", [](ReportManager& self, py::function callback) {
            self.setUiCallback([callback](const ReportData& data) {
                py::gil_scoped_acquire acquire;
                py::dict result;
                result["track_id"] = data.track_id;
                result["frame_index"] = data.frame_index;
                result["timestamp_ms"] = data.timestamp_ms;
                result["x"] = data.x;
                result["y"] = data.y;
                result["z"] = data.z;
                callback(result);
            });
        }, py::arg("callback"),
           "Register UI callback function.\n\n"
           "Args:\n"
             "    callback: Callable that receives ReportData as dict")
        .def("receive_report", &ReportManager::receiveReport,
             py::arg("data"),
             "Process a single report data.\n\n"
             "Args:\n"
             "    data: ReportData instance")
        .def("is_file_open", &ReportManager::isFileOpen,
             "Check if CSV file is open.")
        .def("get_total_reports", &ReportManager::getTotalReportsProcessed,
             "Get total number of reports processed.")
        .def("reset", &ReportManager::reset,
             "Reset ReportManager state (empty function).\n\n"
             "Resets nothing, keeps CSV file open and UI callback intact.");

    // ===== 绑定 TrackManager =====
    py::class_<TrackManager>(m, "TrackManager")
        .def(py::init<std::shared_ptr<ReportManager>, double>(),
             py::arg("report_mgr") = nullptr,
             py::arg("dt") = detect::config::DT,
             "Create TrackManager instance.\n\n"
             "Args:\n"
             "    report_mgr: ReportManager instance (optional)\n"
             "    dt: Frame interval in seconds (default: 0.5)")
        .def("process_frame", [](TrackManager& self,
                                  py::array_t<double> detections,
                                  long long timestamp_ms) {
            // 将numpy数组转换为vector<Point3D>
            std::vector<Point3D> points = ndarray_to_points(detections);
            self.processFrame(points, timestamp_ms);
        }, py::arg("detections"),
           py::arg("timestamp_ms"),
           "Process one frame of detections (centroids).\n\n"
           "Args:\n"
             "    detections: numpy array of shape (N, 3) with centroids\n"
             "    timestamp_ms: Timestamp in milliseconds")
        .def("get_active_track_count", &TrackManager::getActiveTrackCount,
             "Get number of active tracks.")
        .def("get_track_count_by_state", &TrackManager::getTrackCountByState,
             py::arg("state"),
             "Get number of tracks in specified state.\n\n"
             "Args:\n"
             "    state: TrackState enum value")
        .def("reset", &TrackManager::reset,
             "Reset TrackManager state.\n\n"
             "Clears all tracks, resets ID manager, and resets frame counter.");
}
