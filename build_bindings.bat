@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul 2>&1

REM ========================================================
REM  C++ Bindings 编译脚本（独立可调用）
REM  
REM  特性：
REM    - 每次运行都探测 pybind11_DIR，不依赖缓存
REM    - 增量编译：源文件无变化时跳过实际编译
REM    - 编译失败自动尝试全量重编
REM    - 验证 .pyd 产物存在
REM    - 编译错误输出完整日志
REM
REM  用法：
REM    build_bindings.bat          正常编译
REM    build_bindings.bat --clean  清空后全量重编
REM    build_bindings.bat --check  仅检查 .pyd 是否存在
REM
REM  返回值：
REM    0 = 成功（.pyd 已就绪）
REM    1 = 失败（.pyd 未生成）
REM ========================================================

cd /d "%~dp0"

set "BUILD_DIR=build"
set "UI_DIR=UI"
set "LOG_FILE=%BUILD_DIR%\build.log"
set "BINDING_TARGETS=cluster_binding track_binding"

REM ----- 仅检查模式 -----
if "%1"=="--check" (
    if exist "%UI_DIR%\cluster_binding*.pyd" (
        if exist "%UI_DIR%\track_binding*.pyd" (
            echo [√] bindings 已就绪
            exit /b 0
        )
    )
    echo [×] bindings 不存在
    exit /b 1
)

REM ----- 清理模式 -----
if "%1"=="--clean" (
    echo [信息] 清理 build 目录...
    if exist "%BUILD_DIR%" rmdir /s /q "%BUILD_DIR%"
)

REM ========================================================
REM  Step 1: 探测 CMake
REM ========================================================
set "CMAKE_EXE=cmake"
cmake --version >nul 2>&1
if errorlevel 1 (
    set "VS_CMAKE_PATH=C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"
    if exist "!VS_CMAKE_PATH!" (
        set "CMAKE_EXE=!VS_CMAKE_PATH!"
        echo [√] 使用 Visual Studio CMake
    ) else (
        echo [错误] 未找到 CMake！请安装 CMake 3.14+
        exit /b 1
    )
)

REM ========================================================
REM  Step 2: 探测 pybind11（每次运行都做，不依赖缓存）
REM ========================================================
set "PYBIND11_DIR_FLAG="

REM 优先使用虚拟环境中的 pybind11
set "PYBIND11_CMAKE=%~dp0UI\.venv\Lib\site-packages\pybind11\share\cmake\pybind11"
if exist "%PYBIND11_CMAKE%\pybind11Config.cmake" (
    set "PYBIND11_DIR_FLAG=-Dpybind11_DIR=%PYBIND11_CMAKE%"
    echo [√] pybind11 路径: %PYBIND11_CMAKE%
) else (
    REM 回退：检查系统 Python 的 pybind11
    python -c "import pybind11; print(pybind11.get_cmake_dir())" >nul 2>&1
    if not errorlevel 1 (
        for /f "delims=" %%i in ('python -c "import pybind11; print(pybind11.get_cmake_dir())"') do set "PYBIND11_DIR_FLAG=-Dpybind11_DIR=%%i"
        echo [√] pybind11 路径（系统）: !PYBIND11_DIR_FLAG!
    ) else (
        echo [警告] 未找到 pybind11！bindings 可能无法编译。
        echo        请运行: pip install pybind11
    )
)

REM ========================================================
REM  Step 2.5: 检测虚拟环境 Python
REM ========================================================
set "PYTHON_EXE_FLAG="
if exist "%~dp0UI\.venv\Scripts\python.exe" (
    set "PYTHON_EXE_FLAG=-DPYBIND11_FINDPYTHON=ON -DPython_EXECUTABLE=%~dp0UI\.venv\Scripts\python.exe"
    echo [√] 使用虚拟环境 Python: %~dp0UI\.venv\Scripts\python.exe
) else (
    echo [信息] 虚拟环境不存在，使用系统 Python
)

REM ========================================================
REM  Step 3: CMake 配置 + 增量编译
REM ========================================================
if not exist "%BUILD_DIR%" mkdir "%BUILD_DIR%"

REM 判断是否需要配置（首次 或 CMakeLists.txt 有更新）
set NEED_CONFIGURE=0
if not exist "%BUILD_DIR%\CMakeCache.txt" (
    set NEED_CONFIGURE=1
    echo [信息] 首次配置 CMake...
)

if !NEED_CONFIGURE!==1 (
    REM 首次配置：显式传入所有参数
    "!CMAKE_EXE!" -S . -B "%BUILD_DIR%" !PYBIND11_DIR_FLAG! !PYTHON_EXE_FLAG! >"%LOG_FILE%" 2>&1
    if errorlevel 1 (
        echo.
        echo [错误] CMake 配置失败！日志如下：
        echo ----------------------------------------
        type "%LOG_FILE%"
        echo ----------------------------------------
        exit /b 1
    )
    echo [√] CMake 配置完成
) else (
    REM 增量编译：更新 pybind11_DIR（幂等操作，CMake 会忽略无变化的值）
    if defined PYBIND11_DIR_FLAG (
        "!CMAKE_EXE!" -S . -B "%BUILD_DIR%" !PYBIND11_DIR_FLAG! !PYTHON_EXE_FLAG! >nul 2>&1
    )
    echo [信息] 增量编译...
)

REM ========================================================
REM  Step 4: 执行编译
REM ========================================================
"!CMAKE_EXE!" --build "%BUILD_DIR%" --target %BINDING_TARGETS% --config Release >"%LOG_FILE%" 2>&1
set BUILD_RESULT=!errorlevel!

if !BUILD_RESULT! neq 0 (
    echo.
    echo [警告] 增量编译失败，尝试全量重编...
    echo.

    REM 全量重编：删除 build 目录后重新配置
    rmdir /s /q "%BUILD_DIR%"
    mkdir "%BUILD_DIR%"

    "!CMAKE_EXE!" -S . -B "%BUILD_DIR%" !PYBIND11_DIR_FLAG! !PYTHON_EXE_FLAG! >"%LOG_FILE%" 2>&1
    if errorlevel 1 (
        echo.
        echo [错误] CMake 配置失败！日志如下：
        echo ----------------------------------------
        type "%LOG_FILE%"
        echo ----------------------------------------
        exit /b 1
    )

    "!CMAKE_EXE!" --build "%BUILD_DIR%" --target %BINDING_TARGETS% --config Release >>"%LOG_FILE%" 2>&1
    if errorlevel 1 (
        echo.
        echo [错误] 全量重编也失败了！请查看完整日志: %LOG_FILE%
        echo ----------------------------------------
        type "%LOG_FILE%"
        echo ----------------------------------------
        exit /b 1
    )
    echo [√] 全量重编成功
) else (
    echo [√] 编译成功
)

REM ========================================================
REM  Step 5: 复制 .pyd 到 UI 目录
REM ========================================================
set FOUND_PYD=0

if exist "%BUILD_DIR%\bindings\Release\*.pyd" (
    xcopy /y "%BUILD_DIR%\bindings\Release\*.pyd" "%UI_DIR%\" >nul 2>&1
    set FOUND_PYD=1
) else if exist "%BUILD_DIR%\bindings\*.pyd" (
    xcopy /y "%BUILD_DIR%\bindings\*.pyd" "%UI_DIR%\" >nul 2>&1
    set FOUND_PYD=1
)

if !FOUND_PYD!==0 (
    echo.
    echo [错误] 编译完成但未找到 .pyd 文件！
    echo        pybind11 可能未正确安装，请运行: pip install pybind11
    echo        详细日志: %LOG_FILE%
    exit /b 1
)

REM ========================================================
REM  Step 6: 验证产物
REM ========================================================
set VERIFY_OK=1
if not exist "%UI_DIR%\cluster_binding*.pyd" set VERIFY_OK=0
if not exist "%UI_DIR%\track_binding*.pyd" set VERIFY_OK=0

if !VERIFY_OK!==0 (
    echo.
    echo [错误] .pyd 文件验证失败！文件未复制到 UI 目录。
    exit /b 1
)

echo [√] bindings 已部署到 %UI_DIR%\ 目录
exit /b 0
