<h1 align="center">image-layer-extract</h1>
<p align="center"><strong>Agent Skill · 把一张拼合好的图拆成透明分层，并打包成经过校验的分层 PSD</strong></p>
<p align="center"><em>给一张海报，拿回能在 PSD 里逐层移动、替换的图层，并有数字证明它和原图对得上。</em></p>
<p align="center"><strong>中文</strong> · <a href="./README.en.md">English</a></p>
<p align="center"><a href="./LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a></p>
<p align="center"><a href="#about">关于</a> · <a href="#how">工作流程</a> · <a href="#backends">后端与费用</a> · <a href="#install">安装</a> · <a href="#usage">使用</a> · <a href="#limits">已知限制</a> · <a href="#privacy">安全与隐私</a> · <a href="#license">许可证</a></p>
<hr>

<h2 id="about">关于</h2>

`image-layer-extract` 是一个给编程 Agent（Codex、Claude Code 等）用的 Skill。它把一张平面图（海报、拼贴、插画）拆成若干**整幅画布、像素对齐的透明图层**：背景是一张补全了被遮挡部分的不透明 JPEG，前景是 RGBA PNG；最后打包成一个**带图层名的 PSD**，并把 PSD 拼合后的结果和**原图**做数字和肉眼两道比对。

适用场景：

- 要一份能编辑的分层 PSD（换文案、挪主体、替换素材）；
- 要透明 PNG 图层做视差、3D 爆炸图、Live Photo 等动效；
- 手上只有一个想法：先按用户的提示词生成整图，用户认可后再拆。

不适用：需要可编辑文字图层（拆出来的文字是像素，不是文本）、需要蒙版或图层样式的 PSD。截图、密集照片等类型没测过。

<h2 id="how">工作流程</h2>

1. **拿到输入**：现成图片（PNG/JPEG/WebP/GIF），或用户的提示词先生成一张图，用户确认后再继续。
2. **规划图层**：先问图层用途（编辑 / 动效 / 只改文案），按用途决定拆多细；默认角色由后到前为背景、氛围装饰、主体、接触阴影、前景装饰、文字、品牌，单次 3–7 层，并给最大的主体写位置锚点，防止模型把它放大或居中。
3. **生成**：Flow 一次调用返回全部图层；即梦每层一次图生图调用。
4. **校验图层**：`scripts/check_layers.py` 统一成 RGBA，输出 `metrics.json`（尺寸、真透明、背景无洞、叠合 PSNR）和总览图 `sheet.png`，再交给一个没看过提示词的新子 Agent 逐层目检。
5. **只修坏的那层**：用图生图 + “橡皮擦”提示词单独重做，不重跑整套。
6. **打包 PSD 并对照原图校验（每次必做）**：`scripts/make_psd.py` 写出分层 PSD，重新读回文件、用它自己的图层拼合到白底，与原图算 PSNR 和平均绝对误差；装了 ImageMagick 时再独立拼合一次交叉验证。同时生成「原图 | PSD 拼合 | 差异×4 热力图」对比图。≥ 25 dB 为好，20–25 dB 需复查，< 20 dB 判失败（退出码 2）。

提示词模板见 [references/prompts.md](references/prompts.md)，即梦流程见 [references/jimeng.md](references/jimeng.md)，完整步骤见 [SKILL.md](SKILL.md)。

<h2 id="backends">后端与费用</h2>

| 后端 | 需要什么 | 费用 | 特点 |
| --- | --- | --- | --- |
| Google Flow Image Extract（默认） | 第三方开源工具 [gflow-cli](https://github.com/ffroliva/gflow-cli)（`uv tool install gflow-cli`），并用 `gflow auth login` 登录一个**开通了付费 Google AI 方案**的 Google 账号 | 测试中不消耗 Flow 积分，但需要付费方案 | 一次调用出全部图层，约 1.5–2.5 分钟，像素最接近原图 |
| 即梦（Jimeng / Dreamina） | `dreamina-canvas` CLI 已登录（`dreamina-canvas auth status --format json`） | **消耗即梦积分**：测试时 2K 每层 13 积分（7 层 91 积分），以 `node quote` 实际报价为准 | 每层一次 N-3.0 图生图；适合没有 Google AI 方案或无法访问 Google 的用户；照片类元素会被轻度重绘 |

**即梦的确认闸门**：任何即梦生成（首次、修复、抠图）之前，Skill 都会先报价、列出成本表（每层模型、分辨率、积分；合计；当前余额），然后**停下等用户明确确认这个合计**。`scripts/jimeng_layers.py run` 要求 `--confirmed-credits` 等于报价合计，报价变动会直接停止，审批额度绝不超过已确认的金额。

gflow-cli 是独立的第三方项目，与 Google 无关联；本仓库也与 Google、即梦无关联。

<h2 id="install">安装</h2>

安装 Skill（单 Skill 仓库，`SKILL.md` 在仓库根目录）：

```bash
# Codex
npx skills add codyxue06/image-layer-extract -g -a codex -y
# Claude Code
npx skills add codyxue06/image-layer-extract -g -a claude-code -y
```

其他 Agent 可用 `npx skills add --help` 查看 `-a` 支持的名称。

脚本依赖：Python 3.10+，推荐 [uv](https://docs.astral.sh/uv/)，用 `uv run --with ...` 临时拉取依赖，不用装进系统环境：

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

装好后直接对 Agent 说「把这张海报拆成图层，给我一个分层 PSD」并附上图片，Skill 会按上面的流程走。

脚本也可以单独用。以下命令都在 Skill 根目录执行，`<job>` 是任务目录：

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

`make_psd.py` 的输出：`<name>.psd`、`<name>_verify.json`（结构检查、`psd_vs_source_psnr_db` 等）和 `<name>_vs_source.png`。退出码 1 表示结构检查失败，2 表示与原图差距过大（< 20 dB）；只拆部分元素的测试可加 `--allow-partial`。

<h2 id="limits">已知限制</h2>

- 拆出来的文字是栅格图像，不是可编辑文字；PSD 只有像素图层，没有图层组、蒙版和效果。
- 柔和的半透明效果可能丢失：测试中标题后面的一层白色光晕不在任何图层上。需要在提示词里点名，并挂到所属的文字层。
- 接触阴影容易丢（蛋糕架、鞋子、纸张底边、握罐子的手指）；把阴影和主体写在同一层的提示词在一次测试中成功。
- 主体可能被放大或居中：提示词缺少“裁切不重绘”段落和位置锚点时 PSNR 掉到 10–18 dB；两者都写时所有测试都保持原位。
- 某一层可能悄悄漏掉一个小元素（测试中漏过一条竖排小字），务必对照原图核对文字。
- 应在前面的小部件（握住罐子的手指）如果归到后面的图层，会跑到后面去，需要单独成层。
- 即梦：按层收费；照片类元素平均绝对误差 4.7–6.2（Flow 1.5–3.0）；背景可能在被移走的阴影处留下淡色污迹。
- 只在海报、拼贴、插画上测过（Flow 3 张图，即梦 2 张图）；超过 7 层（测过一次 8 层）、截图和密集照片未充分测试。PSD 用 psd-tools、ImageMagick 和 macOS 快速查看读回过，尚未在 Photoshop 本体中打开验证。

<h2 id="privacy">安全与隐私</h2>

- 本 Skill 不保存任何凭据。gflow-cli 和 dreamina-canvas 各自管理登录状态，不要把 Cookie、Token 或账号信息写进 Skill 文件。
- `jimeng_layers.py` 不打印、不记录积分确认令牌；写入 `<job>/jimeng_log/` 的 CLI 回包会把令牌替换为 `[redacted]`。
- 图片会上传到你选用的第三方服务（Google Flow 或即梦），请遵守它们的条款，别上传无权处理的图片。
- `.gitignore` 默认忽略任务产物（`*.psd`、`raw/`、`jimeng_log/`），避免把图片和日志误提交。

<h2 id="license">许可证与贡献</h2>

代码和文档以 [MIT](LICENSE) 协议发布。仓库不包含任何第三方图片、字体或模型。gflow-cli、dreamina-canvas、psd-tools 等依赖各自遵循自己的许可证。

欢迎提 Issue 和 PR，尤其是新图片类型、更多层数或 Photoshop 实测的结果。
