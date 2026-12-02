# 打工药丸 Skills

复制下面这句，发给你正在使用的 Agent 即可安装。

> 帮我安装这个 skill：`npx -y @workpill/skills add workpill-ppt`

自己安装也可以在终端运行同一条命令。安装器需要带 npm 的 Node.js 22.20 或更高版本。

## 给执行安装的 Agent

用户希望在当前 Agent 中使用 Workpill PPT。可以执行终端命令时，请运行 `npx -y @workpill/skills add workpill-ppt`。默认安装给本宿主、跨项目使用。用户已指定目标或项目范围时使用对应参数。非交互环境提示无法识别宿主时，用自己的目标名追加 `--agent` 重跑；当前宿主确实无法判断时再问用户。已有开发版或本地改动时保留并告诉用户。

安装完成后，报告目标、实际位置及第一次调用方法。客户端需要导入或授权时，请给出具体文件和操作。无法执行终端命令时，把命令交给用户在本机终端运行。

## 本地使用

| 目标 | 安装参数 | 用户入口 |
| --- | --- | --- |
| Codex、Pi、Grok Build | `--agent codex,pi,grok` | 三者共用标准技能目录 |
| Claude Code | `--agent claude-code` | 新会话输入 `/workpill-ppt` |
| Google Antigravity | `--agent antigravity` | 项目用标准目录，个人目录按宿主配置定位 |
| WorkBuddy 桌面版 | `--agent workbuddy` | 个人安装生成 ZIP，再到「技能 → 添加技能 → 上传技能」选择该文件 |
| WorkBuddy 代码项目 / Code CLI | `--agent workbuddy --project` / `--agent codebuddy` | 使用 .codebuddy 技能目录 |

终端支持多选。非交互环境仅在识别到宿主或明确提供目标时安装。在共享目录中安装一次，其他读取同一目录的 Agent 也能看见。加 `--project` 安装到当前项目，仅供本机使用；团队成员在自己的机器执行安装命令即可。安装器使用用户目录的持久化内容，不依赖 npx 临时缓存。原生 Windows 使用目录联接。安装器卸载共享入口时，在仍有其他登记目标的情况下保留该入口。

```sh
npx -y @workpill/skills list
npx -y @workpill/skills doctor workpill-ppt
npx -y @workpill/skills@latest update workpill-ppt
npx -y @workpill/skills remove workpill-ppt --agent pi
```

输出支持 `--json`。在当前范围执行 update 会更新已经登记的入口，首次安装和升级都会保留同名开发目录和修改过的文件。WorkBuddy 导入参与桌面客户端自己的启停、升级与卸载流程。

## 开始制作

在新对话中说「用 Workpill PPT 做一份季度汇报，先给我看三个方向」。技能会先出代表页，按你的选择继续制作。制作端使用 Python 3.10+（或可提供 Python 的 uv）、Node 和 Playwright；字体、缺少的 Python 库、Node 库及无头浏览器在首次用到时准备。可以从技能目录执行 `node scripts/workpill.mjs prepare` 提前准备，`node scripts/workpill.mjs doctor` 检查。Linux 还需系统具备 Chromium 所需的运行库。无内置浏览器的宿主可将本机预览链接交给用户。

安装和导入包只含技能、参考库和制作脚本。13 个静态字体另以 `@workpill/ppt-fonts` 发布，按版本和 SHA-256 校验，在同一用户下共享。导入的技能需允许脚本运行和首次下载依赖。宿主工具授权仍由使用者管理。

## 构建与发布

在源码仓库根目录运行下面的命令，选择 `patch`、`minor` 或 `major`。脚本统一升版、打包并实测从上一版升级。验证通过后，输入完整版本号确认发布到 npm，或按回车保留本地产物。

```sh
python3 installer/release.py
```

Workpill PPT 与安装器共用产品版本号，字体包独立升版。已验证的产物保存在 `dist/vX.Y.Z/`。源码仓库的 `RELEASE.md` 说明发布、重试与回退步骤，`CHANGELOG.md` 记录各版变化。

## 许可证

打工药丸原创代码、Skill 文本和 P01–P63 灰色版式使用 [MIT 许可证](LICENSE)。演示外壳、概览页、S01–S20 样张及其总览图，以及 HTML 转 PPTX 转换器的上游实现，来自花叔的 [huashu-design](https://github.com/alchaincyf/huashu-design)。Skill 和 WorkBuddy ZIP 随附上游的完整 [MIT 许可证](https://github.com/alchaincyf/huashu-design/blob/master/LICENSE)。字体和其他第三方依赖保留各自的许可证与署名。
