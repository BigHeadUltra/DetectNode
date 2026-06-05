/**
 * pybind11 binding for C++ DBSCAN clustering algorithm
 *
 * Exposes the DBSCAN class from Cluster/ to Python via numpy arrays.
 * Input: numpy array of shape (N, 3) with float64 coordinates
 * Output: tuple of (labels_array, centroids_array)
 */

#include <pybind11/pybind11.h>
#include <pybind11/numpy.h>
#include <pybind11/stl.h>

#include "DBSCAN.h"
#include "DetectConfig.h"

namespace py = pybind11;

/// Convert numpy (N,3) float64 array to std::vector<Point3D>
static std::vector<Point3D> ndarray_to_points(py::array_t<double> arr) {
    // 防御性编程：检查数组是否为C-contiguous
    // 注意：!的优先级高于&，必须使用括号
    if (!(arr.flags() & py::array::c_style)) {
        throw std::runtime_error("Expected C-contiguous numpy array");
    }
    
    auto buf = arr.request();
    if (buf.ndim != 2 || buf.shape[1] != 3) {
        throw std::runtime_error("Expected numpy array of shape (N, 3)");
    }
    size_t n = buf.shape[0];
    const double* ptr = static_cast<const double*>(buf.ptr);
    std::vector<Point3D> points(n);
    for (size_t i = 0; i < n; ++i) {
        points[i].x = ptr[i * 3 + 0];
        points[i].y = ptr[i * 3 + 1];
        points[i].z = ptr[i * 3 + 2];
    }
    return points;
}

/// Python wrapper around DBSCAN
struct PyDBSCAN {
    DBSCAN impl;

    PyDBSCAN(double eps, int min_pts) : impl(eps, min_pts) {}

    /**
     * Run DBSCAN and return (labels, centroids).
     *
     * @param points  numpy array of shape (N, 3), float64
     * @return tuple:
     *   - labels: numpy int32 array of shape (N,), cluster ID per point (-1=noise)
     *   - centroids: numpy float64 array of shape (M, 3), one row per cluster
     */
    py::tuple run_full(py::array_t<double> points) {
        auto pts = ndarray_to_points(points);
        DBSCANResult result = impl.run_full(pts);

        // Convert labels to numpy array
        size_t n_labels = result.point_labels.size();
        py::array_t<int> labels_arr(n_labels);
        auto labels_buf = labels_arr.request();
        int* labels_ptr = static_cast<int*>(labels_buf.ptr);
        for (size_t i = 0; i < n_labels; ++i) {
            labels_ptr[i] = result.point_labels[i];
        }

        // Convert centroids to numpy (M, 3) array
        size_t n_clusters = result.centroids.size();
        py::array_t<double> centroids_arr({n_clusters, size_t(3)});
        auto centroids_buf = centroids_arr.request();
        double* centroids_ptr = static_cast<double*>(centroids_buf.ptr);
        for (size_t i = 0; i < n_clusters; ++i) {
            centroids_ptr[i * 3 + 0] = result.centroids[i].x;
            centroids_ptr[i * 3 + 1] = result.centroids[i].y;
            centroids_ptr[i * 3 + 2] = result.centroids[i].z;
        }

        return py::make_tuple(labels_arr, centroids_arr);
    }
};

PYBIND11_MODULE(cluster_binding, m) {
    m.doc() = "C++ DBSCAN clustering algorithm binding";

    py::class_<PyDBSCAN>(m, "DBSCAN")
        .def(py::init<double, int>(),
             py::arg("eps") = 2.0,
             py::arg("min_pts") = 5,
             "Create DBSCAN instance.\n\n"
             "Args:\n"
             "    eps: neighborhood radius in meters (default: 2.0)\n"
             "    min_pts: minimum neighbors for core point (default: 5)")
        .def("run_full", &PyDBSCAN::run_full,
             py::arg("points"),
             "Run DBSCAN clustering.\n\n"
             "Args:\n"
             "    points: numpy array of shape (N, 3), float64\n"
             "Returns:\n"
             "    tuple: (labels, centroids)\n"
             "        labels: int32 array (N,), cluster ID per point (-1=noise)\n"
             "        centroids: float64 array (M, 3), cluster centroids");
}
