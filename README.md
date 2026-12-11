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
