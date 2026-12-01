# 量子线路编辑器（Quantum Circuit Editor）

桌面量子线路编辑与理想态仿真工具。支持单比特门、双比特门、参数扫描、布居和相位可视化，以及 JSON、OpenQASM 3 和图片导出。

## 下载 Mac 应用

从 [v1.0 发布页](https://github.com/GaryMiley/qc-curcuit/releases/tag/v1.0) 下载 `QuantumCircuitEditor-macos-arm64.zip`，解压整个文件夹，然后打开其中的 `QuantumCircuitEditor.app`。适用于 Apple Silicon Mac，要求 macOS 14 或更新版本。应用内含 Python 和运行依赖，可以离线使用。`examples/` 中有 Bell 态和 GHZ 线路。

此应用未做 Apple Developer ID 签名或公证；首次打开时，macOS 可能需要你手动确认来源。桌面原始包的说明见 [Start Here.txt](Start%20Here.txt)，完整操作说明见 [Manual.md](Manual.md)。

## 从源码运行

仓库的 `circuit_editor/` 是从上述桌面应用包中提取的 Python 源码。在带 Tkinter 的 Python 3.13 环境中，从仓库根目录运行：

```sh
python3 -m pip install -r requirements.txt
python3 -m circuit_editor
```

Release 中的 Mac 应用压缩包是已有的构建产物；此仓库未包含原始构建脚本。源码依赖 NumPy 和 Pillow。
