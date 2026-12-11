# 运行接口

CLI 的 `<组> <动作>` 对应 `POST /v1/<组>/<动作>`。请求与结果均为 JSON。命令成功返回状态 0，请求或状态错误返回 2。HTTP 使用 400 表示请求不合法，404 表示对象不存在，409 表示记录身份与已存内容冲突。

| 组 | 动作 | 请求和主要结果 |
|---|---|---|
| `sheet` | `define` | `sheet, anchors, grid, groups`。`grid` 是等宽整数行。`groups` 为 `{group,points}` 的数组，物理坐标采用零起的 `[行,列]`。同一组至少两点。 |
| `sheet` | `show`, `groups`, `stats` | `sheet`。分别返回样板、查验点及样板像素计数。 |
| `sheet` | `group`, `footprint`, `pixel`, `window` | `sheet` 加 `group`、`point` 或 `window`。窗口由 `{row,column,height,width}` 表示，边缘可截尾。 |
| `exposure` | `start`, `send`, `finish` | 开始含 `run,sheet,tiles`，上传含 `run,tile,samples`，封账含 `run`。样本字段为 `intensity,area`，可选 `valid` 布尔值。 |
| `exposure` | `status`, `tile`, `trace`, `audit` | 观察到件记录、分片内容、某强度到件面积和有效性。`tile` 支持 `offset,limit`。 |
| `rank` | `report`, `overview`, `counts` | 用 `run` 读取已封账采集。`report` 可以传 `values`，秩为化简后的有理数字符串，无数据的秩是 `null`。 |
| `rank` | `band`, `bands`, `shares`, `compare` | 查询区间面积、分片面积份额或两个采集批的差异。`band` 含两端点，`bands` 使用半开区间。 |
| `palette` | `quote`, `issue` | `run,groups`。`issue` 还需 `map`。`quote` 返回可行性、候选表数、误差、所选组及待复验组。 |
| `palette` | `show`, `inspect`, `ranges`, `provenance` | `map`，`inspect` 还需 `intensities`。读取签发表、指定灰阶、各档覆盖及来源指纹。 |
| `film` | `expose`, `export`, `metadata`, `rows` | `film`，曝光还需 `map`。生成便携片、导出、读取字节布局与逐行数据。 |
| `film` | `validate`, `coverage`, `compare` | 校验 `portable`，定位物理 `window` 在字节流覆盖范围，或比较两个成片字节。 |
| `viewer` | `install`, `show`, `point`, `window`, `lines` | 安装含 `panel,portable`，其余传 `panel` 或附查询坐标。`show` 含实际显示的 `rows`。 |
| `viewer` | `summary`, `track`, `boundary`, `adjacent`, `examine` | 查看安装片的频数、列轨迹、四边、相邻码和定位值。 |
| `reader` | `inspect`, `collect`, `show`, `scope` | 查验含 `panel,group`，签收还需 `pickup`。`show` 用 `pickup`，`scope` 用 `panel`。 |
| `reader` | `recheck`, `catalog`, `uptake`, `uncollected`, `ledger` | 核对验收结果来源、分页读取、查看组状态及汇总签收结果。 |

## 便携片

文档顶层是 `{body,stamp}`。`body.format` 标为 `gray2-msb-row-v1`，包含来源 `film,sheet,map,map_stamp`、`width,height`、查验点 `groups`、`selected,held` 和小写十六进制 `payload`。载荷为自上而下逐行写入，每个像素占两位，高位在先。每行独立占 `ceil(width / 4)` 字节，行尾未用低位填零。`stamp` 是 `body` 的规范 JSON SHA-256，以小写十六进制表示。规范 JSON 对象键排序、无多余空白且使用 ASCII 转义。

## 标识和范围

记录名称含 1 到 32 个字符，以小写拉丁字母开头，后面允许小写字母、数字及连字符。画面最大 64 列、48 行。强度整数取值为 0 到 4095，并可设置样板的黑白端点。有效曝光面积为整数。每个采集批最多 32 个声明分片。单张分档表的最大强度域为 32 个值。
