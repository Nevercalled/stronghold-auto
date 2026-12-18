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

商店核心在 src/shop.cpp。调用方传入同一商店连续两次独立采集的识别结果、按优先级排列的目标和预留金币。choose 最多返回一个购买建议。confirmed 同时核对原卡槽已空及扣款金额。未确认时需要暂停并重新识别，不应自动再次购买。play.py 通过 session_probe 使用共用 C++ 会话，依次核对稳定商店、确认页与成交后的完整卡槽。手机适配层额外检查确认文字和目标名称。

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

## Windows 离线 OCR

使用 Python 3.12 和 Windows 简体中文 OCR 语言包。运行 `python -m pip install -r requirements-windows.txt` 后，用 `python src/win_ocr.py 图片路径` 检查识别结果。每行依次输出图片序号、归一化中心坐标 x 和 y、文本。坐标原点为左上角。

`python shop_screen.py 图片路径` 会自动选择 Windows OCR。商店字段解析沿用 2400×1080 布局，其他分辨率只能做通用文字识别。实机购买前需单独验证金币、价格、卡名和确认页。

## 离线开发与集中验收

安装 Pillow 并准备 CMake、C++20 工具链后，在仓库根目录执行 `python offline_check.py`。脚本构建核心，运行 CTest 和 Python 测试，回放合成场景以及可选的 captures 截图，检查存在的外部缓存。不会启动 ADB、发送输入或下载图片。每次输出保存在 build/reports 下独立目录。

- synthetic.jsonl 记录合成观测、建议动作、原因和从零开始的卡位。样例见 samples/rounds.json。每个文件表示一局，id 递增，revision 由调用方在切换商店时更新。ready_allowed 表示上游已经核验布阵和准备条件，时间预算以毫秒计。
- captures.jsonl 只记录截图识别。没有可靠费用、时间、归属等证据时不推断购买。summary.json 列出待复核图片和字段。未提供截图时 captures 为 0。
- 只运行单个场景可用 `python replay.py samples/rounds.json build/example.jsonl`，输出必须是新文件。页面跳转由输入提供，合成回放不代表真实通关。

实机联调留到离线模块集成后集中进行。先核验只读页面与费用，再验证单步输入和中断恢复，最后按 docs/testing.md 分模式验收。实机入口尚未接入自动布阵、完整策略生成、整局重启恢复与跨端执行。

### 阵容与经济回放

`samples/strategy.json` 是固定商店的合成对照。批量检查会把三种偏好下的选择、成本、余额和输入预测写入报告目录的 strategy.json。单独运行可用 `python replay.py samples/strategy.json build/strategy-demo.jsonl`。

plan.pool 表示可获取的干员，initial_owned 表示本局初始持有名单。auto 从 docs/lineups.md 三套伊比利亚候选中筛选可补齐且核心人数足够的阵容，按缺少人数最少锁定。没有可用阵容时回放报错。人数按原生归属去重，不推断实际激活。当前仅支持补缺，未处理同名进阶与替换。

每帧须给出本人持有名单 owned、整备区空位 bench_free、维持现状的 baseline，以及候选的 forecast。legal 为真才参与比较。danger 越低越好，margin 越高越好，layers 按锁定核心逐项提供。预测来自用例，尚未接入战力估算。C++ 会过滤超出预留预算的候选，并与不购买比较。三种偏好为 clear、balanced、growth，帧内 preference 可覆盖默认配置。

布阵回放用 `python replay.py samples/formation.json build/formation-demo.jsonl`。样例使用合成格位、部署容量及岗位需求，覆盖部署、换人、进阶、动作核验和准备。带 layouts 的场景单独验证布阵。综合场景 samples/integrated.json 用 integrated 配置依次回放购买、部署、换人、进阶、准备与结算。每次只允许一个待核验动作。批量检查输出 integrated.jsonl。场景中的棋盘和页面均来自合成观测。

### 离线中断与续跑

用 `python replay.py samples/integrated.json build/interrupted.jsonl --stop-after 3` 在付款确认处截断回放。用 `python replay.py samples/integrated.json build/resumed.jsonl --resume-from build/interrupted.jsonl` 校验已有观测与决策，再继续处理后续帧。新文件保留完整记录，控制台只统计新增决定。批量检查会自动运行这一用例。此功能重建离线决策状态，实机输入交付和恢复仍需单独接入。

### 输入记录与恢复

execution.py 提供输入发送接口和 SQLite 记录。调用方需要传入已核验画面、逻辑动作对应的坐标、有效时间及设备发送函数。发送前记录意图，发送后记录返回状态，再由决策状态机提供下一帧的核验结果。超时或进程中断会保留待核验记录，同一设备的后续输入被拒绝。若记录停在发送前状态，确认旧发送进程已退出后，才可根据新的画面证据恢复。自动运行入口尚未连接此模块，测试只使用模拟发送函数。

`python capture_run.py samples/capture-purchase.json captures build/capture-purchase.jsonl --simulate-delivery build/capture-purchase.sqlite` 使用本机历史截图验证四卡位购买。清单只标注局号、归属、商店版本和回放时间预算，卡名、费用、确认位置和扣款均从截图读取。批量检查在截图齐全时自动执行。purchase_run.py 另提供逐帧执行接口，调用方提供观察流和发送函数，测试使用模拟发送。

截图报告同时读取当前 1600×900 休整界面的剩余部署位。只在识别到商店和部署 HUD 后填值。部署位变化可辅助核验，具体干员、格位及朝向仍须单独确认。付款发出前记录预期余额和完整卡槽。超时后，可在同局、同回合、同商店版本下用两张新画面核对收据。

### 首回合实拍回放

`offline_check.py` 在截图齐全时生成 board-placements.json 和 capture-round.json。前者核对备战区、空格、缩放后的朝向选择及归位后的右向标记。后者按拍摄顺序核对购买、部署和进入战斗。最后一次购买只读出目标空槽和正确扣款，另一个卡位在 0 金币时无法确认，所以记录为部分证据。

坐标和格位编号限定于当前 1600×900 沙漠棋盘的已标定位置。未知干员和朝向保留为空或未知。实拍回放只读截图，不触发游戏输入。

`deployment_run.py` 提供两组已标定的拖动和朝向手势。拖动后先核对朝向界面中的干员和目标格，朝向手势发出后再核对备战区、格位、朝向与剩余部署位。两次输入独立写入 SQLite。准备开战要求两帧都确认指定格位和朝向，且金币为零。现有“开战前”实拍截图中的灰喉朝向读不出，正向准备测试使用合成补足的数据。所有执行测试通过模拟发送完成。

重启后可显式调用 `deployment_run.recover_board`，传入新画面流、已重新打开的输入记录、设备名、发送函数和截止时间。仅在确认原发送进程退出后才传入 `sender_stopped=True`。恢复要求同局、同回合、本人视角和递增帧号。

- 拖动超时后，两帧朝向界面都确认目标干员和格位才发送朝向手势，随后核对部署结果。
- 朝向超时后，两帧都要确认备战格清空、目标格干员及朝向正确、剩余部署位减少一。准备超时后，两帧都须处于已准备、战斗或领袖战页面。这两种恢复均不发送输入。
- 缺少部署前证据的旧记录保留待核验状态。换位仅支持离线断点回放。单独调用恢复函数只核验当前动作，整局续跑由 run_match 协调。

### 首回合统一执行回放

`simulate_round.py` 用同一条观测流和同一份 SQLite 输入记录串联购买、部署、朝向确认和准备。任一步骤未核验，后续步骤暂停。批量检查生成 round-execution.json，记录发送的模拟指令和合成帧编号。此用例混用历史截图与明确标注的补帧、未读卡槽和朝向补值，用来验证执行流程。纯实拍证据仍见 capture-round.json。自动运行入口尚未连接真实设备。

### 整局断点恢复

运行 `python simulate_match.py samples/match-execution.json captures build/restart.sqlite build/restart.json --restart-after 5`。两个输出文件需使用新路径。模拟程序在第 5 帧后重新打开 SQLite，从第 6 帧继续。批量检查会对比连续与中断两次模拟的指令、逐回合结果、结算三项，任一不一致即失败。

调用 `run_match` 续跑时，传入原数据库、设备名、原计划和配置，指定 `resume_game` 为原局号，并从严格更新的帧号开始。只在旧发送进程已退出时传 `sender_stopped=True`。设备、局号、布局、分辨率、模式、核心组或计划不匹配时不能继承进度。旧数据库缺少整局记录时不会猜测完成位置。

整局按已核验的输入顺序重建已完成的步骤。选卡后中断时，先在 C++ 核心重放已保存的两张商店观测，不执行点击，再用新确认页核实。付款恢复最多读取两张新画面。选卡转付款、拖拽转朝向时，前一个动作的核验和下一动作的登记在同一 SQLite 事务内完成。未解决的动作会阻止后续步骤。结算按设备和局号去重。

2400×1080 的 `play.py` 只执行一次购买，局号和商店版本限定于本次调用，默认本人视角。调用预算为 30 秒，选卡及确认各要求剩余至少 1 秒。这是本地执行限制，尚未标定实际游戏倒计时。该入口不使用 1600×900 的坐标或整局数据库。

### 整局离线执行与只读设备预览

`simulate_match.py` 执行预设回合计划，等待战斗、联防或领袖阶段结束后再读取下一回合商店。过期商店画面会被忽略，跳过战斗、缺少回合计划或断线会暂停。批量检查始终运行六回合合成样例。历史截图齐全时，另运行由混合首回合和合成后续回合组成的样例，并生成两份独立报告。

集中联调时，可用 `python device_preview.py --serial 设备序列号 --frames 3 --output build/device-preview` 采集三张截图。输出目录须为新目录，包含按顺序编号的原图及 observations.jsonl。用 `python device_preview.py --png 截图1.png 截图2.png` 可对历史截图使用同一识别入口。

预览记录分辨率、采集时间和识别时间。1600×900 使用现有商店和沙漠棋盘识别，2400×1080 复用手机页面识别，卡名和报价仍用四格与五格商店回放单独核验。视角归属在预览中保留未知。

整局模拟按设备和局号在同一个 SQLite 库中去重。本人当前回合缺少战斗证据、结算回合不一致或胜负未知时暂停。已完成的局号不会再次发送输入。跨设备测试时请同时检查[回放缺失项与标注对照](samples/README.md#跨设备回归检查)。

### 联调耗时

只读预览分别报告 capture_ms 与 recognition_ms。若要细分 2400×1080 单次购买流程，在现有 play.py 命令加 `--timing`。计时写到标准错误，分别记录前台查询、ADB 截图传输、PNG 校验与写盘、旧版预览识别、ADB 输入、等待画面、商店 OCR、C++ 决策。用 replay 模式加此参数可测历史图片的 OCR 和决策，不触发设备输入。 macOS 的 play.py 现在在单次购买内复用 Vision 进程。更新代码后，使用上述 swiftc 命令重新构建 build/ocr。识别仍使用原始分辨率。

macOS 历史购买回放可加 `--regions --timing` 比较局部文字 OCR 和整图 OCR。局部模式保留文字原始像素和独立价格识别，当前仅用于回放。
