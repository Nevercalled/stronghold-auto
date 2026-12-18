# 第一阶段样本

从项目根目录运行 `.venv/bin/python samples/verify.py`。逐个核对已收录图片的哈希、尺寸和解码结果，未核验候选只统计数量。此检查需要本地图片，不连接设备。

- [本机清单](frames.csv)对应 captures 下 62 张原始图片，含 4 张系统负样本。按文件名定位，ID 仅作本批引用。页型为人工观察，模式和回合结合相邻截图标注，未核实值留空。action 是用于检查的预期行为，不是输入事件日志。observe 仅观察，hold 表示阻止普通购买。卡位从 1 开始。15–17 为拜松购买片段，58–61 为镜匠片段。50–52 为晋级奖励，57 为升级确认。部分截图已参与标定，不能充当独立测试集。
- [外部清单](external.csv)取自[高效雅雅](https://github.com/LBEILC/StrongholdAssistant/tree/000ae7cb38ad82be3ba597ce9ae503d65450c292/src/StrongholdAssistant.Tests/TestData)和[鸿雪](https://github.com/bingyunhe/hongxue-stronghold-companion/tree/098c9014ba47fff7c64730c5b5534c6e96bc18d0/src/HongxueCompanion.Tests/TestData)。202 条路径按 Git blob 去重后 175 项，2026-12-15 已逐图核对并完成标注，含 113 张完整画面和 62 张局部素材。source 指向固定提交。已核验文件在 build/research/external，若本地缓存丢失，可按 source 原图及 file 列恢复。原图仅本地研究，不随代码分发。保留上游署名与[权利说明](https://github.com/LBEILC/StrongholdAssistant/blob/000ae7cb38ad82be3ba597ce9ae503d65450c292/NOTICE)。
- full 为完整视口，region 为裁剪图或大面积遮罩图，candidate 未核验。unknown 表示画面无法确认模式。仅可用 region 测试局部字段。外部图片不推断操作顺序、视角归属或真实胜率。两类清单均不包含合成数据。

## 目前可验证的范围

| 样本 | 可用证据 | 不可推断 |
|---|---|---|
| asp36、37、46、47、62、66、125 | 终极模拟装备、商店、棋盘、信息和准备状态 | 联防、领袖战和最终胜负 |
| asp3、asp4、asp5 | 绝境或险境的领袖相关画面，商店展开与收起 | 终极模拟领袖战 |
| asp69、asp83、asp98、hx5、asp156 | 规程 1、10、12、16 的商店或开局 | 规程 20 |
| asp51、hx13、hx20、hx24、asp140 | 资金不足、同名卡、冻结、售出等识别场景 | 完整购买过程 |
| asp12、asp13 | 结算局部文字 | 本人完整盟约、团队结算全页 |

## 合成观测与实拍缺口

[场景文件](phase-one.json)的 source 固定为 synthetic。个人规程 20 样例检查失败结算去重。多人终极样例检查联防、队友视角、领袖、本人结算与三项共同层数。所有局号、帧号、归属、难度、胜负和层数都由测试构造。难度仅为场景标签，测试验证页面事件序列，不验证难度识别、规则倍率或实战成绩。预期行为来自[状态机](../docs/state-machine.md)和[验收口径](../docs/testing.md)。

真实数据仍缺规程 20、联防、终极领袖和完整结算。asp109 是险境领袖战的额外对照，当前识别器仍返回 unknown。禁止依据截图文件名补全观测。参考数值、估算和缺失规则的来源见[数据快照](../docs/catalog.md)，不能用来代替支付、阶段或胜负证据。

仅检查外部缓存时，运行 `python samples/verify.py --only external`。仅核对本机截图用 `--only frames`。省略参数时仍要求两套数据齐全。

战斗识别使用同尺寸画面的 HUD 区域。普通战斗使用本地极速截图 1797249607763155900 标定，用 1797249625402679600 复测。领袖战使用 asp3，覆盖所见的 1920×1080 绝境布局。asp12 和 asp13 只输出结算文字和领袖击败提示的局部证据。批量检查将外部对照写入 external-combat.json。联防、终极领袖和完整结算仍缺足够的全页样本。

## 跨设备回归检查

运行 `python offline_check.py` 后，检查本次 build/reports 目录里的 summary.json。missing_captures 按回放场景列出缺少的原始截图。round-execution 缺帧时，混合整局回放也会跳过。captures 和 build 缓存不随 Git 同步，合成回放通过不代表实拍回放已执行。

labeled_pages 仅对本机清单中有同名文件的页面做对照，matched 表示页型一致，mismatched 表示错分，unknown 包括主动拒识的系统页。review 同时记录未知字段和页面冲突。使用前用 `python samples/verify.py --only frames` 验证原图。20:9 手机弹窗特征使用编号 51、57 以及原 cards.json 的购买确认模板。phone_pages.json 的朝向、准备确认、零资金商店和五格商店分别用编号 28、35、39、58 标定。8 张系统、转场和加载样本应保持未知。该批次包含标定帧，不能当成独立准确率。

批量检查允许外部缓存不完整，summary.json 的 missing_external 列出缺失 ID。已存在的文件仍执行完整校验。单独执行 samples/verify.py 默认严格要求所有标注文件齐全。

## 第二阶段购买回放

[镜匠五格购买](phone-purchase.json)对应本机清单 58–61。卡名、价格、余额与卡位根据截图及本机识别结果整理。对局标识、本人视角、版本和时间预算为回放设定。JSON 的 detail.slot 从 0 开始，3 对应清单第 4 格。确认页必须独立提供 slot_count，缺失或与选卡时不一致就停止付款。

运行 `.venv/bin/python offline_check.py` 可核对等待、选卡、确认、成交四步。该用例只回放标注值，不重新识别原图。2400×1080 画面不能通过 quick16 坐标执行。
