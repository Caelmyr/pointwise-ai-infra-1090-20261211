# 工程布局

| 职责 | 源码目录 | 记录 |
|---|---|---|
| 样板坐标 | `src/chromareel/sheets` | 裁切前强度矩阵、物理标点 |
| 采集封账 | `src/chromareel/exposure` | 分片收据、封账清单 |
| 校准查阅 | `src/chromareel/ranks` | 从已封账采集读出的直方图与秩 |
| 分档表签发 | `src/chromareel/palettes` | 一张盖有来源摘要的分档表 |
| 曝光与出片 | `src/chromareel/film` | 带物理坐标和打包字节的可携带文档 |
| 现场装片 | `src/chromareel/viewer` | 每个工位装片所读到的像素矩阵 |
| 验片交接 | `src/chromareel/reader` | 观察范围、回执及按组登记 |

样板与采集的名称在注册后绑定内容，分片重传允许规范化后相同的采集记录。封账在所有声明分片到齐后形成，包含各分片的摘要。分档表引用已封账的扫描，实物范围由同一张表和样板坐标给出。用于现场装片的可携带文档可以送入独立的验片目录。

命令行和 HTTP 共用动作注册表。记录以规范 JSON 写入暂存文件，通过同目录的原子发布提交。新记录以名称索引，并发请求可以重放同内容。`sheet`、`exposure`、`palette`、`film`、`viewer` 和 `reader` 各组的查阅动作可用于跟踪记录来源。
