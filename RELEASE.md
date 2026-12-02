# Workpill PPT 版本与发布

这个仓库维护 Workpill PPT 的源码、安装器、字体清单和发布记录。用户通过 npm 安装，WorkBuddy 桌面用户也可以导入同版 ZIP。维护者从当前工作目录准备版本，再确认将同一批已验证的产物发布到 npm。

## 版本怎么定

| 对象 | 约定 |
| --- | --- |
| Workpill PPT 和安装器 `@workpill/skills` | 当前安装器内置一个 Skill，两者使用同一个产品版本号。安装器修复、Skill 指令、模板或制作脚本发生需要交付给用户的变化，都按影响给产品升版。 |
| 字体包 `@workpill/ppt-fonts` | 独立升版。只有包内字体、授权文件或字体包本身的元数据改变才发新版。每个产品版本锁定一个确切的字体包版本。 |
| WorkBuddy ZIP | 跟随产品版本。同一次构建生成的 ZIP 随对应 Git Release 分发。 |
| Git 与 npm | `main` 接收开发改动，发布提交打 `vX.Y.Z` 标签。npm 的 `latest` 指向推荐稳定版。有公开试用需求时，将 `X.Y.Z-rc.1` 发到 `next`。 |

| 从 0.1.0 开始的例子 | 版本选择 |
| --- | --- |
| 修复导出漏字，现有命令和项目仍然可用 | 产品 `0.1.1`，字体继续用 `0.1.0` |
| 新增一种导出能力或支持一个新宿主 | 产品 `0.2.0`，字体按实际变动决定 |
| 替换有问题的字体文件 | 为字体包发修复版，更新字体清单、哈希及产品中的引用，同时发一个新的产品版本，让用户通过一次升级取得修复 |
| 只改贡献说明、仓库首页或维护文档 | 直接合入仓库。需要让 npm 页面也显示新版 README 时，随下一个产品版本发布 |

在 `0.x` 期间，删除命令、提高最低运行版本、改变安装路径或让旧项目需要迁移，至少升次版本并写明迁移及回退条件。命令、安装记录和项目格式可以长期承诺兼容时，再发布 `1.0.0`。之后不兼容改动升主版本。采用语义化版本，并在更新记录中把对用户的影响说清楚。[语义化版本规范](https://semver.org/lang/zh-CN/)

## 每次修改与发版

在仓库根目录执行以下命令，按提示选择 `patch`、`minor` 或 `major`。也可以直接执行 `python3 installer/release.py patch`。维护端使用 Python 3.12+ 和带 npm 的 Node.js 22.20+。

```sh
python3 installer/release.py
```

1. **准备改动。** 在 `CHANGELOG.md` 的「待发布」写下用户可观察到的变化。脚本按选定幅度计算下一版，统一更新安装器、锁文件和 Skill 清单，并把「待发布」内容归到有日期的新版本下。
2. **准备字体。** 脚本将当前字体和授权文件与上版安装器的清单比较。内容相同就复用已发行字体包。内容有变化时，默认给字体独立升一个 patch，并更新产品对字体的精确引用。需要指定幅度或修改字体包元数据时，可用 `python3 installer/release.py minor --fonts minor`。
3. **打包验证。** 脚本在临时目录按依赖锁安装、打包，核对安装器与 WorkBuddy ZIP 的版本、许可证和内容。它还会安装上一版、升级到本版、切回上一版，并运行多宿主、并发、本地修改保护和失败恢复检查。上一版 tgz 优先取自本地发布目录，缺少时从 npm 取得确切版本。涉及字体变更时还会逐件核对字体包内的文件和授权文本。涉及渲染、宿主或旧项目格式的业务改动，在发布前另外验证对应功能。
4. **查看结果。** 全部验证通过后，脚本才写回源码版本和更新日志，并把安装器 tgz、ZIP、必要的新字体包和校验清单 `release.json` 放入 `dist/vX.Y.Z/`。各版分开保存。如果写回过程被中断，再运行准备命令即可继续已验证的那一版。在确认前可以回车退出，手动提交源码与版本文件、打 `vX.Y.Z` 标签，并在 Git Release 附上 ZIP 和校验值。
5. **确认发布。** 在终端输入脚本显示的完整版本号才会发布到公共 npm。脚本先复核本地摘要，需要时先发新字体，再以 `candidate` 发布安装器。它读回线上摘要，在隔离目录从 npm 安装上一版、升级至候选版，最后更新并核对 `latest`。已存在且摘要相同的版本可复用。非交互调用只准备产物。[npm 发布标签](https://docs.npmjs.com/adding-dist-tags-to-packages/)

稍后发布或失败重试时传入已经准备好的确切版本。以 `0.1.1` 为例。

```sh
python3 installer/release.py publish 0.1.1
```

发布沿用本机 npm 登录与双因素认证。维护脚本处理稳定版。如另行发行公开预览，使用独立的 `-rc.N` 版本和 `next` 标签。

维护者复验 Linux 安装兼容性时，从仓库根目录运行 `installer/scripts/docker-dev.sh check` 检查共享 Docker 环境。入口默认从 `~/.codex/skills/` 查找 `shared-docker-development`，设置过 `CODEX_HOME` 时从该目录的 `skills/` 查找。用户通过 npx 安装 Skill 无需 Docker。

## 用户怎么升级

| 目的 | 命令 |
| --- | --- |
| 首次安装稳定版 | `npx -y @workpill/skills@latest add workpill-ppt` |
| 查看托管安装的版本和位置 | `npx -y @workpill/skills@latest list workpill-ppt` |
| 升级已有个人安装 | `npx -y @workpill/skills@latest update workpill-ppt` |
| 升级当前项目安装 | 在原项目执行 `npx -y @workpill/skills@latest update workpill-ppt --project` |
| 试用已发布的预览版 | 在专用测试项目执行 `npx -y @workpill/skills@next add workpill-ppt --agent codex --project` |
| 将已有个人安装切回指定版本 | 例如 `npx -y @workpill/skills@0.1.0 update workpill-ppt`。项目安装追加 `--project` |

当前安装器按本次 npx 选中的包内容更新已经登记的入口。`--version` 显示这次运行的安装器版本，`list` 显示实际安装的 Skill 版本。WorkBuddy 桌面个人安装会生成对应版本的 ZIP，用户需要在客户端重新导入。若安装器报告保留本地改动，先备份或迁出个人修改，再处理该入口。

## 发布中断或版本有问题

- **字体成功、安装器失败。** 用 `npm view <包名>@<版本> dist.integrity` 查已经发布的包，与留存 tgz 校验。相同则从缺少的一步继续。遇到网络或权限错误先恢复查询，只有明确查无版本才按新版本发布。
- **候选版有缺陷。** 保留原 `latest`，修复后另发新版本。npm 上已使用的包名和版本号无法覆盖。[npm publish](https://docs.npmjs.com/cli/v11/commands/npm-publish/)
- **稳定版有缺陷。** 维护者可把 `latest` 指回上一稳定版，读回标签确认，并在发行说明写明受影响版本与恢复步骤。已安装用户需在原安装范围运行确切版本的 `update`。如果新版本改过项目或安装记录格式，先验证旧版可读或按该版本的迁移说明恢复。修复后以新版本发布。

## 开源仓库建立时

- **历史起点。** 2026-12-02 已核对两个 npm 包的 `latest` 均为 `0.1.0`，本地保留的两个 tgz 与 npm 的 SHA-512 一致。建立基线时，安装器代码及 Skill 内容与发布包相符，仓库 README 已有后续修改。在更新日志记录这次历史发布，从下一次由 Git 构建的版本开始建立精确的提交与标签对应关系。[首版验证记录](兼容性验证.md)
- **仓库归属。** 维护者选定公开仓库地址后，在安装器包和字体包生成的元数据中填写 `repository`，将问题反馈指向同一仓库。
- **许可证。** 原创代码和 Skill 文本使用 MIT，根目录的 `LICENSE` 随安装器、Skill 和 ZIP 分发。字体随附各自的 OFL，样张已有单独许可文本，随包保留第三方材料所需的署名和授权说明。
- **后续 CI。** 维护脚本可以在 CI 中准备并验证版本，正式发布由维护者确认。如果将来选用 GitHub Actions，可为两个 npm 包分别配置受信任发布工作流。[npm Trusted Publishing](https://docs.npmjs.com/trusted-publishers/)
