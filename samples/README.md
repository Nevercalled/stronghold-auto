# 第一阶段样本

从项目根目录运行 `.venv/bin/python samples/verify.py`。逐个核对已收录图片的哈希、尺寸和解码结果，未核验候选只统计数量。此检查需要本地图片，不连接设备。

- [本机清单](frames.csv)对应 captures 下 62 张原始图片，含 4 张系统负样本。按文件名定位，ID 仅作本批引用。页型为人工观察，模式和回合结合相邻截图标注，未核实值留空。action 是用于检查的预期行为，不是输入事件日志。observe 仅观察，hold 表示阻止普通购买。卡位从 1 开始。15–17 为拜松购买片段，58–61 为镜匠片段。50–52 为晋级奖励，57 为升级确认。部分截图已参与标定，不能充当独立测试集。
- [外部清单](external.csv)取自[高效雅雅](https://github.com/LBEILC/StrongholdAssistant/tree/000ae7cb38ad82be3ba597ce9ae503d65450c292/src/StrongholdAssistant.Tests/TestData)和[鸿雪](https://github.com/bingyunhe/hongxue-stronghold-companion/tree/098c9014ba47fff7c64730c5b5534c6e96bc18d0/src/HongxueCompanion.Tests/TestData)。202 条路径按 Git blob 去重后 175 项。source 指向固定提交。已核验文件在 build/research/external，若本地缓存丢失，可按 source 原图及 file 列恢复。原图仅本地研究，不随代码分发。保留上游署名与[权利说明](https://github.com/LBEILC/StrongholdAssistant/blob/000ae7cb38ad82be3ba597ce9ae503d65450c292/NOTICE)。
- full 为完整视口，region 为裁剪图或大面积遮罩图，candidate 未核验。unknown 表示画面无法确认模式。仅可用 region 测试局部字段。外部图片不推断操作顺序、视角归属或真实胜率。两类清单均不包含合成数据。

## 目前可验证的范围

| 样本 | 可用证据 | 不可推断 |
|---|---|---|
| asp125 | 终极模拟准备状态及队伍栏 | 联防、领袖战和最终胜负 |
| asp3、asp4、asp5 | 绝境或险境的领袖相关画面，商店展开与收起 | 终极模拟领袖战 |
| asp69、asp83、asp98、hx5、asp156 | 规程 1、10、12、16 的商店或开局 | 规程 20 |
| asp51、hx13、hx20、hx24、asp140 | 资金不足、同名卡、冻结、售出等识别场景 | 完整购买过程 |
| asp12、asp13 | 结算局部文字 | 本人完整盟约、团队结算全页 |

下一批按规程 20、多人联防、终极领袖、完整结算及连续动作前后帧的顺序补缺。优先复核已有候选，再补公开实战资料。未取得实图的分支需单列合成测试。

仅恢复外部缓存时，运行 `python samples/verify.py --only external`。仅核对本机截图用 `--only frames`。省略参数时仍要求两套数据齐全。

战斗识别使用同尺寸画面的 HUD 区域。普通战斗使用本地极速截图 1797249607763155900 标定，用 1797249625402679600 复测。领袖战使用 asp3，覆盖所见的 1920×1080 绝境布局。asp12 和 asp13 只输出结算文字和领袖击败提示的局部证据。批量检查将外部对照写入 external-combat.json。联防、终极领袖和完整结算仍缺足够的全页样本。
