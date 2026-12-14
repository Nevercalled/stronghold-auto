# 源码依据与取舍

| 核对位置 | 发现 | 项目决策 |
|---|---|---|
| [GarrisonFarm](https://github.com/UnknownGlyph/GarrisonFarm/blob/main/garrison_farm.py#L1338-L1426) | 固定布局给部分干员预留安全位，其他干员优先覆盖敌方路径。第 1517 行开始衔接购买与部署 | 先建立可复现的固定站位基准，按地图和领袖分别记录结果。未知地图停止拖动 |
| [MAA](https://github.com/MaaAssistantArknights/MaaAssistantArknights/blob/d9a153e26eff8227be359772d65781433caa34c5/src/MaaCore/Config/StrongholdProtocol/StrongholdProtocolConfig.cpp#L7-L105) | 购买列表顺序决定优先级，另有替补、形态和小队黑名单配置 | 首版使用有序名单与替补，记录每次跳过或购买的原因 |
| [鸿雪](https://github.com/bingyunhe/hongxue-stronghold-companion/blob/098c9014ba47fff7c64730c5b5534c6e96bc18d0/src/HongxueCompanion.Core/Services/PurchaseFrameEvidence.cs) | 后续帧至少间隔 120 毫秒且摘要不同 | 帧变化只能说明画面更新。购买还要核对卡槽和资金，无法确认时先重读，避免重复点击 |
| [高效雅雅](https://github.com/LBEILC/StrongholdAssistant/blob/main/src/ASPAssistant.Core/Placement/ClearSimulator.cs#L418) | 模拟结果支持按权重聚合 | 后期对多个候选站位排序，按敌人和地图核对预计漏怪与实战差值 |
| [MaaFramework](https://github.com/MaaXYZ/MaaFramework/blob/main/source/MaaAndroidNativeControlUnit/Manager/AndroidNativeControlUnitMgr.cpp#L16-L90) | Android Native 管理器涉及外部库、触控尺寸和显示设备配置 | 尽早验证普通真机的授权、截图和输入，不能据接口存在推定 APK 可用 |

以上为关键文件抽查。MaaAutoReverse、ASP 本轮仅定位到 autoreverse/runner.py 和 ShopStateStabilizer.cs，下载超时，未验证具体算法。复用第三方代码或素材前核对许可与分发条件。


## 本地实现差距

- shop_screen.py 使用 Apple Vision 与固定画幅。play.py 能核验单次购买。还缺少对局身份、超时和跨页恢复。
- src/shop.cpp 已支持优先名单与资金预留。shop_probe 只传递购买所需数据，确认页和成交目前由 Python 核验。round_one.py 仍有固定开局条件。
- 已有截图适合个人商店回归。多人联防、个人高规程和多盟约增长需要独立样本。参考项目的通关表现不作为本项目基线。

## 后续取证

按[玩法清单](game-mechanics.md)建立来源表。优先核对当前周期游戏内描述与真实结果，其次核对公开资料。第三方实现仅提供候选算法。对来源冲突的数值保留双方记录，在独立样本验证前禁用依赖该数值的自动决策。

## 2026-12-14 固定版本复核

本次获取仓库目录与所需源文件，没有运行第三方程序。以下结论更新上文的首次抽查。ASP 商店稳定器和模拟器已取回，MaaAutoReverse 仍未复核。

| 源码 | 可复查行为 | 采用与限制 |
|---|---|---|
| [GarrisonFarm 购买](https://github.com/UnknownGlyph/GarrisonFarm/blob/fd373c9b1ab1e8fbb52ad78b8da4c461ab325abb/garrison_farm.py#L1146-L1166)及同文件 1347 行部署 | 查不足提示和详情标签，普通购买比较余额，零费用有单独分支。固定布局先检查拾取状态 | 引入免费事件的独立核验场景。仅看到余额降低仍不足以判定买对目标 |
| [MAA 配置](https://github.com/MaaAssistantArknights/MaaAssistantArknights/blob/d9a153e26eff8227be359772d65781433caa34c5/src/MaaCore/Config/StrongholdProtocol/StrongholdProtocolConfig.cpp#L7-L105) | 依据列表位置生成优先级，另解析替补、形态和黑名单 | 保留有序名单作对照组，评估多盟约动态选择比固定名单多获得多少层 |
| [鸿雪购买帧](https://github.com/bingyunhe/hongxue-stronghold-companion/blob/098c9014ba47fff7c64730c5b5534c6e96bc18d0/src/HongxueCompanion.Core/Services/PurchaseFrameEvidence.cs) | 时间差与 SHA-256 变化共同筛选后续画面 | 倒计时也会改变摘要，必须继续校验目标卡位 |
| [高效雅雅稳定器](https://github.com/LBEILC/StrongholdAssistant/blob/000ae7cb38ad82be3ba597ce9ae503d65450c292/src/ASPAssistant.Core/Services/ShopStateStabilizer.cs#L21-L90) | 每次命中刷新位置，默认连续两次缺失才清除旧标记 | 可用于显示，已过期的标记禁止用于支付 |
| [高效雅雅模拟器](https://github.com/LBEILC/StrongholdAssistant/blob/000ae7cb38ad82be3ba597ce9ae503d65450c292/src/ASPAssistant.Core/Placement/ClearSimulator.cs#L436) | 多场结果按权重合并，倒下状态按占比判断 | 领袖和高危波次另报最差损失，避免均值掩盖少数致命失败 |

数据规模、例外和待核实项目见[研究数据库](catalog.md)。
