# Dog Serial Com

Dog Serial Com 是一个面向 Windows 的本地串口助手，由 **Purefox** 维护。它改写为纯 Python + PySide6 + PySerial 架构，不依赖浏览器，也不会采集或上报任何串口数据，适合嵌入式设备、模组验证和产线测试等场景。

## 能力一览

- 🎯 **单一串口**：专注串口调试，没有 BLE、云同步、在线统计等额外逻辑。
- 🔍 **实时日志**：HEX/ASCII 双视图，自动/手动编码切换，支持一键保存。
- 🧰 **参数集中**：波特率、数据位、停止位、校验位、流控与文本编码全部放在同一面板。
- 📨 **分离式发送面板**：即时发送 + 预设循环，预设可配置名称、内容、间隔。
- 🐶 **像素主题**：默认自带“Chunky Dog”像素海报 (`serial_assistant/assets/fox.png`)，可替换为自己的风格。

## 快速开始

```bash
# 克隆或下载本仓库
cd SerialAssistant
python -m venv .venv
.venv\Scripts\activate           # PowerShell
pip install -r requirements.txt
python -m serial_assistant.app   # 启动 GUI
```

> 需要 Python 3.10 及以上版本，请提前安装对应串口驱动。

## 一键运行 / 打包

项目自带 PowerShell 辅助脚本，默认在仓库根目录执行：

```powershell
# 1. 自动创建/复用 .venv，安装依赖并启动应用
.\scripts\run_app.ps1

# 如需强制重建虚拟环境（比如切换 Python 版本）
.\scripts\run_app.ps1 -ReinstallVenv

# 2. 打包为独立 exe（基于 PyInstaller）
.\scripts\build_exe.ps1           # 输出位于 dist/DogSerialCom/DogSerialCom.exe
.\scripts\build_exe.ps1 -Clean    # 先清理 build/ 再重新打包
```

脚本会自动安装 `pyinstaller`、`PySide6` 等依赖，无需额外步骤。若要在 CI 或非 Windows 环境执行，可直接参考脚本内容改写为 shell/bash 版本。

## 使用提示

1. 打开后先在左侧“连接参数”里选择端口及串口参数，点击“连接串口”。
2. “文本编码”默认自动探测，可切换为 UTF-8 / GBK / GB2312 / Big5 / ISO-8859-1。
3. 发送区的“预设循环”可维护多条命令：填写内容与间隔，保存后选中并启动循环即可按设定周期发送。
4. 接收区可切换 HEX / ASCII 视图；需要归档数据时点击“保存日志”会生成 UTF-8 文本。
5. 自定义主题：将任意 PNG 覆盖 `serial_assistant/assets/fox.png` 后重新启动即可。

## 打包 Windows EXE

```bash
pip install pyinstaller
pyinstaller ^
  --name "DogSerialCom" ^
  --noconfirm ^
  --noconsole ^
  serial_assistant/app.py
```

生成的 `dist/DogSerialCom/DogSerialCom.exe` 可直接复制到其他 Windows 主机使用。如需签名或自定义图标，请编辑 PyInstaller 生成的 `.spec`。

## 目录结构

```
serial_assistant/
├── app.py            # 主窗口、串口逻辑、发送/接收界面
├── assets/
│   └── fox.png       # 像素狗主题图，可替换
├── __init__.py
pyproject.toml        # PEP 621 项目描述，可用于 pip install .
requirements.txt      # 运行依赖（PySide6、pyserial、charset-normalizer）
README.md
LICENSE
```

## 授权

Dog Serial Com 按 MIT License 开源。你可以自由使用、修改或二次分发，但请保留许可声明和版权信息。商业使用前请务必确认串口设备与数据的合法性。若有建议或想法，欢迎联系 **Purefox**。祝调试顺利！
