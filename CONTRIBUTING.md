# 参与贡献

欢迎通过 [Issues](https://github.com/Kw1013gg/workpill-ppt/issues) 描述使用场景、宿主、系统、版本、复现步骤和预期结果。使用虚构数据，删除客户材料、令牌和本机私人路径。安全问题请先阅读[安全反馈](SECURITY.md)。

开发环境使用 Git、Python 3.12+、带 npm 的 Node.js 22.20+。从分支提交小范围 PR，说明受影响的用户行为、验证结果和仍需人工检查的项目。引入素材或依赖时补齐来源、许可与再分发依据，保留上游署名。

| 改动 | 对应检查 |
| --- | --- |
| 维护文档 | 核对相对链接和命令 |
| 发布逻辑 | `python3 tests/test_release.py`，使用模拟 registry |
| 安装器与打包 | `python3 installer/ci.py package`，临时打包并隔离安装 |
| 预览面板 | 准备 Pillow、项目 Node 依赖及 Playwright Chromium 后，执行 `python3 tests/test_panel_upgrade.py` 和 `python3 tests/test_shop.py` |
| 导出与字体 | `python3 installer/ci.py package --export`，需要联网准备运行时和已发布字体 |

产品文件按 Git 清单打包。请检查新文件是否已包含，避免提交临时安装目录、验收回执、生成的 PPT 或个人配置。发布步骤见[版本与发布](RELEASE.md)。
