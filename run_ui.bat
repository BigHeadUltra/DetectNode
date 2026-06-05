@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul 2>&1
echo ========================================
echo 点云播放与轨迹跟踪演示系统
echo ========================================
echo.

cd /d "%~dp0"

REM 标记文件，记录环境是否已配置
set ENV_MARKER=.env_configured

REM ========== 环境检查与配置 ==========
if not exist "%ENV_MARKER%" (
    echo [首次运行] 正在配置环境...
    echo.

    REM --- 检查 Python ---
    python --version >nul 2>&1
    if errorlevel 1 (
        echo [错误] 未找到 Python！
        echo 请安装 Python 3.11 或更高版本：https://www.python.org/downloads/
        pause
        exit /b 1
    )
    echo [√] Python 已安装

    REM --- 创建 Python 3.11 虚拟环境 ---
    if not exist "UI\.venv\Scripts\python.exe" (
        echo [信息] 创建 Python 3.11 虚拟环境...
        python3.11 -m venv UI\.venv
        if errorlevel 1 (
            echo [错误] 虚拟环境创建失败，请确保安装了 Python 3.11
            pause
            exit /b 1
        )
        echo [√] 虚拟环境已创建
    ) else (
        echo [√] 虚拟环境已存在
    )

    REM --- 配置 pip 镜像源（清华源） ---
    echo [信息] 配置 pip 镜像源...
    UI\.venv\Scripts\pip.exe config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple >nul 2>&1
    UI\.venv\Scripts\pip.exe config set global.trusted-host pypi.tuna.tsinghua.edu.cn >nul 2>&1

    REM --- 安装 Python 依赖 ---
    echo [信息] 安装 Python 依赖...
    UI\.venv\Scripts\pip.exe install --upgrade pip
    UI\.venv\Scripts\pip.exe install -r UI\requirements.txt pybind11
    echo [√] Python 依赖安装完成

    REM --- 创建标记文件 ---
    echo environment_configured > "%ENV_MARKER%"
    echo.
    echo [完成] 环境配置完成！
    echo.
) else (
    echo [信息] 环境已配置，跳过 setup
)

REM ========== 编译 C++ bindings ==========
echo.
call build_bindings.bat
if errorlevel 1 (
    echo.
    echo [错误] bindings 编译失败，无法启动 UI。
    echo        请检查上方的错误信息，或尝试: build_bindings.bat --clean
    pause
    exit /b 1
)

REM ========== 启动 UI ==========
echo.
echo [启动] 正在启动 UI...
echo.

cd UI

REM 使用虚拟环境 Python 3.11
set PYTHON_EXE=.venv\Scripts\python.exe

%PYTHON_EXE% main.py %*

if errorlevel 1 (
    echo.
    echo [错误] 程序异常退出，错误代码: %errorlevel%
    pause
)

cd ..
echo.
echo [完成] 程序已退出。
