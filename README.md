# Workpill PPT · 打工药丸

Workpill PPT 是一个帮你做中文 PPT 的 Skill，装在 Codex、Claude Code 等工具里就能用。你可以给它一个题目，也可以把旧稿和客户的模板一起发过去，让它照着改。

**先看两页，再决定整份 PPT 怎么排。**

比如你要做季度汇报，它会用同一份材料，把封面和销量对比页各排出三种样子，放在一起给你挑。喜欢 B 的封面、A 的数据页？在对话里告诉它，剩下的页就按你选的样子做。

开会前临时要换个数字，直接用 PowerPoint 打开做好的 PPTX 就能改。

[看看 83 个排版例子](https://github.com/Kw1013gg/workpill-ppt/blob/main/references/specimens.md)

## 怎么装

用 Codex、Claude Code 这类能跑命令的工具，直接把下面这句话发过去就行。

> 帮我装一下 Workpill PPT。请运行 `npx -y @workpill/skills add workpill-ppt`。装好后告诉我怎么用。

也可以自己装。打开电脑上的终端，粘贴这行，按回车。

```sh
npx -y @workpill/skills add workpill-ppt
```

安装需要 Node.js 22.20 或更高版本和 npm。如果终端问你装到哪里，选平时用的工具就好，可以多选。

看到「入口已安装」和安装路径，就可以开个新对话试试了。

**WorkBuddy 桌面版还要手动导入。** 看到「待客户端导入」后，打开 WorkBuddy，点「技能 → 添加技能 → 上传技能」，选刚才生成的 ZIP 文件。

## 第一次用，试试做个季度汇报

把这段话发到新对话里就能试。里面的数字是编的，你可以换成自己的。

> 用 Workpill PPT 帮我做一份 6 页的季度汇报，给门店经理看。上季度卖了 800 杯咖啡，这季度卖了 1,200 杯，其中 300 杯是外卖。先给我看封面和销量对比页，其他页等我选好再做。

点开预览，三组样稿都能放大看。看完可以这样回。

> 封面用 B，把照片去掉，标题再大一点。销量那页用 A，帮我标出比上季度多卖了 400 杯。

如果只是改旧稿里的几行字，直接把文件发过去，说清楚改哪一页就行。

> 把第 4 页的「预计 6 月上线」改成「7 月 10 日上线」，其他地方别动。

做完后，你可以在预览里翻页，下载 PPTX 和 PDF。只想拿到 PPTX，提前说一声就好。聊天窗口打不开预览的话，把它给你的本机链接复制到这台电脑的浏览器里。

## 没装上，或者装完用不了？

**看到「未识别当前宿主」怎么办？** 安装器没认出你用的是哪个工具。把工具名加到安装命令末尾，比如装到 Codex 就这么写。

```sh
npx -y @workpill/skills add workpill-ppt --agent codex
```

| 你用的工具 | 加在命令末尾的参数 | 装好后怎么用 |
| --- | --- | --- |
| Codex | `--agent codex` | 在新对话里输入 `$workpill-ppt` |
| Claude Code | `--agent claude-code` | 在新对话里输入 `/workpill-ppt` |
| Pi | `--agent pi` | 输入 `/skill:workpill-ppt` |
| Grok Build | `--agent grok` | 在对话里说「用 Workpill PPT 做一份汇报」 |
| Google Antigravity | `--agent antigravity` | 在对话里点名 Workpill PPT |
| WorkBuddy 桌面版 | `--agent workbuddy` | 在「技能」里上传 ZIP |
| WorkBuddy 代码项目 | `--agent workbuddy --project` | 在当前项目里使用 |
| Code CLI | `--agent codebuddy` | 在 Code CLI 里使用 |

默认装一次，换个项目也能用。只想给当前项目装，就在项目文件夹里运行命令，末尾加上 `--project`。同事要用的话，在自己的电脑上再装一次。

**装好了，第一次做 PPT 怎么还在下载？** 字体和导出用的浏览器比较大，第一次用到才会下载。请允许你用的工具运行脚本、联网下载缺少的文件。

想知道还缺什么，在终端运行这条命令。

```sh
npx -y @workpill/skills doctor workpill-ppt
```

如果看到「待准备」，让帮你安装的工具在 Workpill PPT 安装目录里依次运行下面两行。

```sh
node scripts/workpill.mjs prepare
node scripts/workpill.mjs doctor
```

制作 PPT 需要 Python 3.10 或更高版本，也可以用 uv 安装 Python。导出时会用到 Node.js 和 Playwright。用 Linux 的话，系统还得装好 Chromium 需要的运行库。

## 怎么更新和卸载

| 想做什么 | 在终端运行 |
| --- | --- |
| 看装在哪儿、现在用的是哪一版 | `npx -y @workpill/skills list` |
| 更新到最新版 | `npx -y @workpill/skills@latest update workpill-ppt` |
| 只卸载 Pi 里的 Workpill PPT | `npx -y @workpill/skills remove workpill-ppt --agent pi` |
| 退回 0.1.0 版 | `npx -y @workpill/skills@0.1.0 update workpill-ppt` |

如果当初只装在某个项目里，更新或卸载时也要回到那个项目，在命令末尾加上 `--project`。WorkBuddy 桌面版更新后要重新导入 ZIP，停用和卸载都在客户端里操作。

Codex、Pi 和 Grok Build 共用一个技能目录。比如你给 Codex 和 Pi 都装了，单独卸载 Pi 后，Pi 里可能还看得到它。为了让 Codex 继续用，安装器会保留那份文件。卸载不会删掉你做好的 PPT。

**换版本前，先把项目文件夹整个备份一份。** 原稿、图片、样稿和你选过的方案放在一起，以后接着改更方便。要退回旧版，先确认旧版能打开现在的项目。

看到「保留本地改动」，先把自己改过的技能文件另存一份。找不到安装记录，或者有几份同名文件分不清时，先别删，保留原目录再排查。

<details>
<summary>想知道文件都放在哪儿？</summary>

技能相关的文件默认放在 `~/.workpill/` 目录下。安装记录在 `installs.json`，技能文件在 `content/`，下载的依赖和字体缓存在 `runtime/`，WorkBuddy 导入包在 `imports/`。如果你改过 `WORKPILL_HOME`，更新和卸载时也要用同一个目录。

安装器会把技能文件留在本机，清理 npx 的临时缓存不会把它删掉。在 Windows 上，安装器通过目录联接让不同工具共用技能文件。13 个字体文件单独放在 `@workpill/ppt-fonts` 包里，同一用户可以共用。下载时会核对版本和每个文件的 SHA-256。

</details>

<details>
<summary>给帮忙安装的 Agent</summary>

请在当前工具里运行 `npx -y @workpill/skills add workpill-ppt`。用户指定了工具或项目范围，就按用户的要求装。无法识别当前工具时，按上表加上 `--agent` 重试，确实判断不了再问用户。多个工具可以写成 `--agent codex,pi,grok`。需要读取命令结果时可加 `--json`。

保留已有的开发版和用户自己改过的文件。装完告诉用户装到了哪里、第一句怎么说。还需要导入 ZIP 或授权时，写清楚选哪个文件、在哪儿操作。如果你没法执行命令，就把完整命令发给用户。

</details>

## 反馈和贡献

遇到问题，可以[提个 Issue](https://github.com/Kw1013gg/workpill-ppt/issues)，写上你用的系统、工具和报错信息。发之前记得遮住账号和客户资料。发现安全问题，请看[安全反馈说明](https://github.com/Kw1013gg/workpill-ppt/blob/main/SECURITY.md)。

[更新记录](https://github.com/Kw1013gg/workpill-ppt/blob/main/CHANGELOG.md) · [参与贡献](https://github.com/Kw1013gg/workpill-ppt/blob/main/CONTRIBUTING.md) · [发布说明](https://github.com/Kw1013gg/workpill-ppt/blob/main/RELEASE.md)

## 许可和致谢

打工药丸原创的代码、Skill 文本和 P01–P63 灰色版式采用 [MIT 许可证](https://github.com/Kw1013gg/workpill-ppt/blob/main/LICENSE)。

演示外壳、概览页、S01–S20 样张及总览图来自花叔的 [huashu-design](https://github.com/alchaincyf/huashu-design)。HTML 转 PPTX 的转换器也在他的代码上做了调整。Skill 和 WorkBuddy ZIP 里都附有[上游 MIT 许可证全文](https://github.com/alchaincyf/huashu-design/blob/master/LICENSE)。字体和其他第三方依赖沿用各自的许可证和署名。
