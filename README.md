# StrongholdAuto

卫戍协议自动作战工具，开发中。[总体设计与开发计划](docs/plan.md) · [验收标准](docs/testing.md)

## 本地验证

需要 CMake 3.16+、C++20 编译器和 Python 3.9+。在项目根目录运行以下命令。

```sh
cmake -S . -B build
cmake --build build
(cd build && ctest --output-on-failure)
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
```

商店核心在 src/shop.cpp。调用方传入同一商店连续两次独立采集的识别结果、按优先级排列的目标和预留金币。choose 最多返回一个购买建议。confirmed 同时核对原卡槽已空及扣款金额。未确认时需要暂停并重新识别，不应自动再次购买。play.py 通过 shop_probe 调用 choose，成交核验由 Python 完成。

## 采集游戏截图

将 Android SDK 的 platform-tools 加入 PATH，或设置 ANDROID_HOME。启动游戏后先列出设备，再把示例序列号替换为实际值。

```sh
python3 device.py devices
python3 device.py -s emulator-5554 capture
```

每次 capture 保存一张原始 PNG 到 captures，打印分辨率与耗时。优先采集默认主题 16:9 横屏的商店购买前后、棋盘、领袖战与结算画面。截图可能含个人信息，仅保留在本地。

手动调试命令 tap x y 和 swipe x1 y1 x2 y2 --ms 350 使用设备原始像素坐标，会立即操作当前前台页面。该脚本直接调用 ADB，未依赖 MaaFramework。

## 当前验证范围

macOS 上通过 C++ 决策测试与 Python 设备工具测试。只读 Android 30 AVD 可发现并截图。开机后两次截图耗时 5634 和 3369 毫秒，系统界面无响应，触控效果待复测。Windows 和独立 APK 尚未验证。

## 真机回放

在虚拟环境安装 requirements.txt 后执行 `python3 vision.py captures/*.png`。程序只读取截图。anchors.json 保存 20:9 默认主题的局部灰度特征，calibrate.py 仅用于从本机首批截图重新生成特征。测试使用本地截图，缺失时跳过真机回放。

2400×1080 手机实测已通过 ADB 分步进入个人极速模拟、选择阿米娅、购买拜松并部署。两次点选之间会出现确认页，拖放后要在变化后的棋盘上另选朝向。旧版 vision.py 只区分第四格拜松、确认、空位与金币 6、4 两种样本。其他数字可能误匹配。不能直接驱动自动购买，尚未接入 C++ 决策。

## 四格与五格商店离线回放

在 macOS 上，从项目根目录完成上述 CMake 构建后运行以下命令。需要本机保留的四张 2400×1080 截图和 Swift 工具链。

```sh
swiftc src/ocr.swift -o build/ocr
python3 play.py replay 镜匠 摆渡人 --reserve 3 --frames \
  captures/1797230153909974000.png captures/1797230672242530000.png \
  captures/1797230677968402000.png captures/1797230683102552000.png
```

replay 只打印模拟点击。前两帧为独立采集的商店，第三帧为确认页，第四帧为成交后商店。目标按参数顺序选择，预留 3 金币。本例预期选中第四格镜匠，扣除 2 金币，剩余 3 金币。回放核对已有画面，无法验证触控实际生效。

shop_samples.json 的 five 和 empty 特征来自第一张截图，分别取自缩放到 800×360 后的金币区域和第三格。只在 OCR 缺失时使用。未识别的卡槽保持未知。回合、资金或布局变化时停止，成交核验失败时不重试。模板尚未跨主题验证。
