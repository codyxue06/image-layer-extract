<p align="center">
  <img src="./assets/banner.png" alt="image-layer-extract · 图层拆分 PSD Skill" width="100%">
</p>

<h1 align="center">image-layer-extract</h1>
<p align="center"><strong>Agent Skill · 把一张拼合好的图拆成透明分层，并打包成经过校验的分层 PSD</strong></p>
<p align="center"><em>给一张海报，拿回能在 PSD 里逐层移动、替换的图层，并有数字证明它和原图对得上。</em></p>
<p align="center"><strong>中文</strong> · <a href="./README.en.md">English</a></p>
<p align="center"><a href="./LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a></p>
<p align="center"><a href="#about">关于</a> · <a href="#demo">效果演示</a> · <a href="#install">安装</a> · <a href="#usage">使用</a> · <a href="#how">工作流程</a> · <a href="#backends">后端与费用</a> · <a href="#limits">已知限制</a> · <a href="#privacy">安全与隐私</a> · <a href="#license">许可证</a></p>
<hr>

<h2 id="about">关于</h2>

`image-layer-extract` 是一个给编程 Agent（Codex、Claude Code 等）用的图像处理 Skill。它把一张平面图（海报、拼贴、插画）拆成若干**整幅画布、像素对齐的透明图层**——背景是补全了被遮挡区域的不透明 JPEG，前景是真透明 RGBA PNG；最后自动打包为**带图层名的分层 PSD**，并把 PSD 重新拼合后的画面与**原图**做数值和肉眼两道比对。

- **要一份能改的分层 PSD**：换文案、挪主体、替换局部素材；
- **要透明 PNG 图层做动效**：直接用于视差滚动、3D 爆炸图、Live Photo 等；
- **手上只有一个想法**：先按你的提示词生成整图，你认可画面后再拆层。

> **边界说明**：拆出来的文字是栅格像素，不是可编辑文字图层；生成的 PSD 仅含像素图层（无图层组、蒙版或图层样式）。目前只在海报、拼贴和插画上测试过，截图、密集照片等类型尚未测试。

<h2 id="demo">效果演示</h2>

<p align="center">
  <img src="./assets/demo-explode.gif" alt="平面海报拆分为 6 个独立透明图层并在 3D 视角下逐层展开与单层选中" width="760">
</p>

| 1. 拆出的 6 张整幅图层（背景补全无洞 + 5 张透明前景） | 2. 打包后的分层 PSD（在线 PSD 编辑器打开，含 6 个命名图层） |
| :---: | :---: |
| <img src="./assets/demo-layers.png" alt="6 张拆出图层总览：补全泳池背景与 5 张透明前景层" width="100%"> | <img src="./assets/demo-psd-editor.png" alt="在线 PSD 编辑器中打开的分层 PSD 与右侧 6 个中文图层名" width="100%"> |

<p align="center"><strong>3. 自动重读 PSD 拼合并对照原图校验（<code>make_psd.py</code> 输出：原图 | PSD 拼合 | 差异 ×4 热力图，本例 <code>33.23 dB · good</code>）</strong></p>

<p align="center">
  <img src="./assets/demo-verify.png" alt="原图、PSD 拼合结果与 4 倍差异热力图对比（PSNR 33.23 dB）" width="100%">
</p>

<p align="center"><sub>注：演示海报由 AI 生成，仅作效果说明；图中出现的商标归其各自权利人所有。</sub></p>

<h2 id="install">安装</h2>

一行命令安装 Skill（单 Skill 仓库，`SKILL.md` 在仓库根目录）：

```bash
# Codex
npx skills add codyxue06/image-layer-extract -g -a codex -y
# Claude Code
npx skills add codyxue06/image-layer-extract -g -a claude-code -y
```

其他 Agent 可用 `npx skills add --help` 查看 `-a` 支持的名称。

**脚本运行依赖**：Python 3.10+，推荐 [uv](https://docs.astral.sh/uv/)，用 `uv run --with ...` 临时拉取依赖，不用装进系统环境：

| 脚本 | 依赖 |
| --- | --- |
| `scripts/check_layers.py` | numpy、Pillow |
| `scripts/make_psd.py` | psd-tools ≥ 1.13、numpy（Pillow 随 psd-tools 一起安装）。更早的 psd-tools 写出的前景层会丢失透明度，脚本会直接报错退出 |
| `scripts/jimeng_layers.py` | 仅标准库，外加 `dreamina-canvas` CLI |

不用 uv 也可以：

```bash
python3 -m venv .venv && . .venv/bin/activate
python3 -m pip install numpy pillow 'psd-tools>=1.13'
```

可选：安装 ImageMagick（`magick` 命令）后，`make_psd.py` 会额外做一次独立拼合交叉校验。

<h2 id="usage">使用</h2>

装好后直接对 Agent 说（并附上图片，或先描述你想生成的画面）：

> 「把这张海报拆成图层，给我一个分层 PSD」

Skill 会自动按下方流程完成规划、拆层、校验、单层修复与 PSD 打包。

脚本也可以单独运行。以下命令都在 Skill 根目录执行，`<job>` 是任务目录：

```bash
# 校验生成的图层（读取 <job>/raw/layer_*），--fit-source 会把尺寸不同的图层缩放到原图尺寸并记录
uv run -q --with numpy --with pillow python -I scripts/check_layers.py source.png <job> [--fit-source]

# 打包 PSD 并对照原图校验；--names 由后到前，每层一个名字（支持中文）
uv run -q --with 'psd-tools>=1.13' --with numpy python -I scripts/make_psd.py <job> --source source.png \
  --names "背景" "主体" "标题"

# 即梦：先报价（不花积分），用户确认合计后再运行
uv run -q python -I scripts/jimeng_layers.py plan <job>/jimeng_spec.json <job>
uv run -q python -I scripts/jimeng_layers.py run <job> --confirmed-credits <已确认的合计>
```

`make_psd.py` 的输出：`<name>.psd`、`<name>_verify.json`（结构检查、`psd_vs_source_psnr_db` 等）和 `<name>_vs_source.png`。退出码 `1` 表示结构检查失败，`2` 表示与原图差距过大（`< 20 dB`）；只拆部分元素的测试可加 `--allow-partial`。

<h2 id="how">工作流程</h2>

1. **拿到输入**：接收现成图片（PNG/JPEG/WebP/GIF），或先按用户的提示词生成整图、等用户确认画面后再继续拆层。
2. **规划图层**：先确认用途（编辑 PSD / 动效 / 只改文案）以决定拆分粒度；默认角色由后到前为背景、氛围装饰、主体、接触阴影、前景装饰、文字、品牌，单次 3–7 层，并为最大主体写位置锚点，防止模型放大或重居中。
3. **提取图层**：Google Flow 一次调用返回全部图层；即梦每层一次图生图调用。
4. **图层校验**：`scripts/check_layers.py` 统一转为 RGBA，输出 `metrics.json`（尺寸一致、真透明、背景无洞、叠合 PSNR）和总览图 `sheet.png`，再交给一个没看过提示词的新子 Agent 逐层目检。
5. **单层修复（仅在需要时）**：只对有问题的一层用图生图 + “橡皮擦”提示词单独重做，不重跑整套拆分。
6. **打包 PSD 并对照原图校验（每次必做）**：`scripts/make_psd.py` 写出命名分层 PSD，重新打开该文件并将它自己的图层拼合到白底，与原图计算 PSNR 和平均绝对误差（装有 ImageMagick 时再独立拼合一次交叉验证，两者通常在 ~0.1 dB 内一致），同时生成「原图 | PSD 拼合 | 差异 ×4 热力图」。`≥ 25 dB` 为好，`20–25 dB` 需复查，`< 20 dB` 判失败（退出码 `2`）；实测完整拆分的 PSD 拼合 PSNR 为 29.9–33.2 dB。

提示词模板见 [references/prompts.md](references/prompts.md)，即梦流程见 [references/jimeng.md](references/jimeng.md)，完整步骤见 [SKILL.md](SKILL.md)。

<h2 id="backends">后端与费用</h2>

| 后端 | 需要什么 | 费用 | 特点 |
| --- | --- | --- | --- |
| **Google Flow Image Extract**（默认） | 第三方开源工具 [gflow-cli](https://github.com/ffroliva/gflow-cli)（`uv tool install gflow-cli`），并用 `gflow auth login` 登录一个**开通了付费 Google AI 方案**的 Google 账号 | 测试中不消耗 Flow 积分，但需要付费方案 | 一次调用出全部图层，约 1.5–2.5 分钟，像素最接近原图 |
| **即梦（Jimeng / Dreamina）** | `dreamina-canvas` CLI 已登录（`dreamina-canvas auth status --format json`） | **消耗即梦积分**：测试时 2K 每层 13 积分（7 层 91 积分），以 `node quote` 实际报价为准 | 每层一次 N-3.0 图生图；适合没有 Google AI 方案或无法访问 Google 的用户；照片类元素会被轻度重绘 |

> **即梦积分确认闸门**：任何即梦生成（首次、修复、抠图）之前，Skill 都会先报价、列出成本表（每层模型、分辨率、积分；合计；当前余额），然后**停下等用户明确确认这个合计**。`scripts/jimeng_layers.py run` 要求 `--confirmed-credits` 等于报价合计，报价变动会直接停止，审批额度绝不超过已确认的金额。

gflow-cli 是独立的第三方项目，与 Google 无关联；本仓库也与 Google、即梦无关联。

<h2 id="limits">已知限制</h2>

- **像素图层（非可编辑文本）**：拆出来的文字是栅格图像，不是可编辑文字；PSD 只有像素图层，没有图层组、蒙版和效果。
- **柔和半透明效果可能丢失**：测试中标题后面的一层白色光晕曾不在任何图层上；需要在提示词里点名，并挂到所属的文字层。
- **接触阴影容易丢失**：如蛋糕架、鞋子、纸张底边、握罐子的手指；把阴影和主体写在同一层的提示词在一次测试中成功保留了半透明投影。
- **主体可能被放大或重居中**：提示词缺少“裁切不重绘”段落和位置锚点时 PSNR 掉到 10–18 dB；两者都写时所有测试都保持原位。
- **细小元素可能漏拆**：某一层可能悄悄漏掉一个小元素（测试中漏过一条竖排小字），务必对照原图核对文字。
- **前后遮挡层次**：应在前面的小部件（如握住罐子的手指）如果归到后面的图层，会跑到后面去，需要单独成层。
- **即梦后端重绘差异**：按层收费；照片类元素平均绝对误差 4.7–6.2（Flow 为 1.5–3.0）；背景曾在被移走的阴影处留下过淡色污迹。
- **已测试边界**：只在海报、拼贴、插画上测过（Flow 3 张图，即梦 2 张图）；超过 7 层（测过一次 8 层）、截图和密集照片未充分测试。PSD 已用 `psd-tools`、ImageMagick、macOS 快速查看及在线 PSD 编辑器读回核对，尚未在 Adobe Photoshop 桌面端本体中打开验证。

<h2 id="privacy">安全与隐私</h2>

- 本 Skill 不保存任何凭据。gflow-cli 和 dreamina-canvas 各自管理登录状态，不要把 Cookie、Token 或账号信息写进 Skill 文件。
- `jimeng_layers.py` 不打印、不记录积分确认令牌；写入 `<job>/jimeng_log/` 的 CLI 回包会把令牌替换为 `[redacted]`。
- 图片会上传到你选用的第三方服务（Google Flow 或即梦），请遵守它们的条款，别上传无权处理的图片。
- `.gitignore` 默认忽略任务产物（`*.psd`、`raw/`、`jimeng_log/`），避免把图片和日志误提交。

<h2 id="license">许可证与贡献</h2>

代码和文档以 [MIT](LICENSE) 协议发布。仓库不包含任何第三方原始图片、字体或模型（`assets/` 中的演示素材均基于 AI 生成的示例海报制作，仅作效果说明，图中涉及的商标归各自权利人所有）。gflow-cli、dreamina-canvas、psd-tools 等依赖各自遵循自己的许可证。

欢迎提 Issue 和 PR，尤其是新图片类型、更多层数或 Photoshop 实测的结果。
