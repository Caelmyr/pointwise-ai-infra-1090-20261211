# ChromaReel 验片站

## 本机运行与探测

Python 3.11，标准库，源码目录为 `src`。在本目录执行以下命令。

```bash
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s tests -p 'test_*.py' -v
export CHROMAREEL_STATE="$(mktemp -d)"
python3 -m chromareel demo
python3 -m chromareel reader show '{"pickup":"rehearsal"}'
python3 -m chromareel bench --repeat 8
python3 -m chromareel fault-replay --seed 74 --repeat 20
```

## 一次验片交付（值班入口）

值班人只交封账批和本次待验组，组顺序无优先级：

```bash
python3 -m chromareel palette deliver '{"run":"lot","groups":["seal","fiber"]}'
python3 -m chromareel reader show '{"pickup":"fiber"}'
python3 -m chromareel reader recheck '{"pickup":"fiber","panel":"lot"}'
python3 -m chromareel reader uncollected '{"panel":"lot"}'
```

`deliver` 自行确定采用范围：优先采用能让最多待验组共用同一张表的集合，其次按面积加权的
平方误差，最后按强度升序比较灰阶码序列取字典序在前的一张。采用、成片、装片和签收都使用
同一张签发卡；若各组只能单独验证，则实际签发至少一组，其余组以 `withheld` 标为
`recheck` 并记录本次缘由，可查看灰阶但不能领取回执。相同输入重跑返回相同记录。
`palette quote` 仍可只做可行性询问；`palette issue` 若会丢掉被点名的组会要求改用 `deliver`。

分片对齐、独立验片站复核和现场样板的完整命令见 [运行接口](docs/SPEC.md)。

`demo` 登记一张样板，封账一次扫描，将联合查验范围签发为分档表，曝光后在验片站装片并领取回执。再次运行同名演练会复用这些记录。`--state` 可以切换采集和验片站的独立落盘目录。

## 分阶段执行

子命令接受 JSON 字符串、带 `@` 的 JSON 文件名或标准输入 `-`，运行结果为 JSON。可用 `python3 -m chromareel routes` 查看子命令。

```bash
python3 -m chromareel sheet define @examples/sheet.json
python3 -m chromareel exposure start @examples/start.json
python3 -m chromareel exposure send @examples/capture.json
python3 -m chromareel exposure finish '{"run":"scan"}'
python3 -m chromareel rank report '{"run":"scan"}'
python3 -m chromareel palette quote '{"run":"scan","groups":["edges","middle"]}'
python3 -m chromareel palette issue '{"run":"scan","map":"card","groups":["edges","middle"]}'
python3 -m chromareel film expose '{"film":"reel","map":"card"}'
```

便携片由 `film export` 导出，放入 `viewer install` 的 `portable` 字段。`reader inspect` 显示实际观测，`reader collect` 生成可通过 `reader show` 查回的记录。字段及可选观察命令见 [运行接口](docs/SPEC.md)。

## HTTP

```bash
python3 -m chromareel serve --port 22350
curl -fsS http://127.0.0.1:22350/healthz
curl -fsS -X POST http://127.0.0.1:22350/v1/reader/show -d '{"pickup":"rehearsal"}'
```

## 可选容器运行

本地可用 `python:3.11-slim` 镜像时可执行 `docker compose up --build`。容器的落盘目录挂载为命名卷，宿主机 HTTP 端口为 `22350`。
