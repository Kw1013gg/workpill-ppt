# Workpill PPT 版本与发布

这个仓库维护 Workpill PPT 的源码、安装器、字体清单和发布记录。用户通过 npm 安装，WorkBuddy 桌面用户也可以导入同版 ZIP。维护者从当前工作目录准备版本，再确认将同一批已验证的产物发布到 npm。

## 版本怎么定

| 对象 | 约定 |
| --- | --- |
| Workpill PPT 和安装器 `@workpill/skills` | 当前安装器内置一个 Skill，两者使用同一个产品版本号。安装器修复、Skill 指令、模板或制作脚本发生需要交付给用户的变化，都按影响给产品升版。 |
| 字体包 `@workpill/ppt-fonts` | 独立升版。只有包内字体、授权文件或字体包本身的元数据改变才发新版。每个产品版本锁定一个确切的字体包版本。 |
| WorkBuddy ZIP | 跟随产品版本。同一次构建生成的 ZIP 随对应 Git Release 分发。 |
| Git 与 npm | `main` 接收开发改动，发布提交打 `vX.Y.Z` 标签。npm 的 `latest` 指向推荐稳定版。`next` 是已经公开、等待验收的同版候选。 |

| 从 0.1.0 开始的例子 | 版本选择 |
| --- | --- |
| 修复导出漏字，现有命令和项目仍然可用 | 产品 `0.1.1`，字体继续用 `0.1.0` |
| 新增一种导出能力或支持一个新宿主 | 产品 `0.2.0`，字体按实际变动决定 |
| 替换有问题的字体文件 | 为字体包发修复版，更新字体清单、哈希及产品中的引用，同时发一个新的产品版本，让用户通过一次升级取得修复 |
| 只改贡献说明、仓库首页或维护文档 | 直接合入仓库。需要让 npm 页面也显示新版 README 时，随下一个产品版本发布 |

在 `0.x` 期间，删除命令、提高最低运行版本、改变安装路径或让旧项目需要迁移，至少升次版本并写明迁移及回退条件。命令、安装记录和项目格式可以长期承诺兼容时，再发布 `1.0.0`。之后不兼容改动升主版本。采用语义化版本，并在更新记录中把对用户的影响说清楚。[语义化版本规范](https://semver.org/lang/zh-CN/)

## 每次修改与发版

维护端使用 Python 3.12+、Node.js 22.20+、npm、Git 和 curl。所有命令在仓库根目录执行。维护者需要本机 open-source-skill-release 的只读校验脚本。公开写入、Git 操作与正式验收由维护者执行。普通 push 与 PR 只验证，不发布。以下以 0.1.0 升至 0.1.1 为例，每个阶段成功后再继续。

### 1. 本地候选

在 CHANGELOG 的「待发布」写明变化。提交前新增的产品资源要先列入 Git 文件清单，打包只读取该清单内的产品文件。确认版本后仅执行一次升版。

```sh
python3 installer/release.py patch &&
python3 installer/release.py local 0.1.1
```

也可以选 minor 或 major。字体或授权文件变化会独立升版，必要时用 --fonts 指定升版幅度。默认复用原字库。脚本按锁文件安装依赖，检查公开文件范围、ZIP、一致性、许可证和本地修改保护，实测上版安装、升级及切回。local 使用隔离的用户目录和空 npm 缓存，从确切 tgz 调用 npx 并导出中文样页，检查可编辑文字与嵌入字体。首次运行需要下载未缓存的运行时。留档在 dist/v0.1.1/，SHA256SUMS 可公开，其他本地回执和源码快照仅供维护者核对。

升版中断后有 .release-ready 时可续跑原命令。已生成版本目录后只重试失败阶段。试包默认写到 dist/preview/package/，目录非空时改用新的 --out 路径。不得覆盖历史交付件。

### 2. 推送和 CI

核对实际文件清单，手动提交、推送 main。等待对应完整提交的 Workpill PPT checks 通过，确认检查范围符合修改内容。CI 的临时包只用于检查。发布脚本会核对本地输入、远端 main 和对应 push 运行，记录确切提交。提交后如源码或产物不符，停止并重新验收受影响部分。

### 3. 公开候选

检查 npm 登录、组织权限及双因素认证，确认本地验收完成。下面的命令先做 dry-run，输入完整版本号才向官方 registry 公开原 tgz，保留原 latest。

```sh
python3 installer/release.py next 0.1.1
```

### 4. 验证公开下载和安装

```sh
python3 installer/release.py verify-next 0.1.1
```

验证 next 指向、登记摘要和原始下载字节，按用户入口空缓存安装，检查可编辑中文、字体嵌入及旧版升级。另行确认受影响的桌面宿主与人工体验。检查结果不替代人工验收。

### 5. 正式切换

```sh
python3 installer/release.py promote 0.1.1 &&
python3 installer/release.py verify-latest 0.1.1
```

只有同一候选已有 next 验证回执、原 latest 和 next 仍匹配，并由维护者再次输入版本号，才切换 latest。之后核对正式下载，并从不带标签的默认入口重新安装测试。

### 6. GitHub Release

复核 dist/v0.1.1/verify-latest.json 中的提交与摘要。维护者为该完整提交创建 v0.1.1 标签并推送，已有同名标签须核对剥离后的提交，冲突时停止。建立正式 GitHub Release，附同一份 workpill-ppt.zip 和 SHA256SUMS，说明 npm 安装、升级和回退方式。最终核对正式状态、标签、默认安装以及附件下载摘要。首版 0.1.0 早于源码仓库，保留[历史验证记录](兼容性验证.md)，不追补无法确定来源的标签。

## 用户怎么升级

| 目的 | 命令 |
| --- | --- |
| 首次安装稳定版 | `npx -y @workpill/skills@latest add workpill-ppt` |
| 查看托管安装的版本和位置 | `npx -y @workpill/skills@latest list workpill-ppt` |
| 升级已有个人安装 | `npx -y @workpill/skills@latest update workpill-ppt` |
| 升级当前项目安装 | 在原项目执行 `npx -y @workpill/skills@latest update workpill-ppt --project` |
| 验收已公开的候选版 | 在专用测试项目执行 `npx -y @workpill/skills@next add workpill-ppt --agent codex --project` |
| 将已有个人安装切回指定版本 | 例如 `npx -y @workpill/skills@0.1.0 update workpill-ppt`。项目安装追加 `--project` |

当前安装器按本次 npx 选中的包内容更新已经登记的入口。`--version` 显示这次运行的安装器版本，`list` 显示实际安装的 Skill 版本。WorkBuddy 桌面个人安装会生成对应版本的 ZIP，用户需要在客户端重新导入。若安装器报告保留本地改动，先备份或迁出个人修改，再处理该入口。

## 发布中断或版本有问题

- **字体成功、安装器失败。** 用 `npm view <包名>@<版本> dist.integrity` 查已经发布的包，与留存 tgz 校验。相同则从缺少的一步继续。遇到网络或权限错误先恢复查询，只有明确查无版本才按新版本发布。
- **候选版有缺陷。** 保留原 `latest`，修复后另发新版本。npm 上已使用的包名和版本号无法覆盖。[npm publish](https://docs.npmjs.com/cli/v11/commands/npm-publish/)
- **稳定版有缺陷。** 维护者可把 `latest` 指回上一稳定版，读回标签确认，并在发行说明写明受影响版本与恢复步骤。已安装用户需在原安装范围运行确切版本的 `update`。如果新版本改过项目或安装记录格式，先验证旧版可读或按该版本的迁移说明恢复。修复后以新版本发布。
