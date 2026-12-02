# 字库与 PowerPoint 嵌入

`assets/fonts/catalog.json` 记录每个静态文件的上游、版本、SHA-256、原始或实例化来源、OS/2 嵌入权限、Office 家族和样式槽。各字体目录含 OFL 许可。思源使用 Adobe 官方 SC 静态 OTF；Noto Sans SC 收录 Regular、Bold，Noto Serif SC 收录 Bold，由官方 Google Fonts 可变字库取固定字重；得意黑为官方 Oblique TTF。制作 HTML 时加载 `assets/fonts/fonts.css`，按 CSS 家族和数字字重排版。避免系统默认字体或合成字重遮盖缺少的文件。

| 思源黑体静态字重 | CSS 数字 | PPTX 的字形表示 |
| --- | ---: | --- |
| ExtraLight | 250 | Source Han Sans SC ExtraLight |
| Light | 300 | Source Han Sans SC Light |
| Normal | 350 | Source Han Sans SC Normal |
| Regular | 400 | Source Han Sans SC |
| Medium | 500 | Source Han Sans SC Medium |
| Bold | 700 | Source Han Sans SC 加粗 |
| Heavy | 900 | Source Han Sans SC Heavy |

PowerPoint 的常规、粗体、斜体、粗斜体槽不能直接表示七档。除 Bold 外，上表使用各文件声明的 Office 家族及常规槽。尤其要区分字体的 Normal（350）与 CSS 关键字 normal（400）。思源宋体 SemiBold 也有独立 Office 家族。使用通用对照命令可将相同文案和数字直接写入浏览器样页与可编辑 PPTX；本地 HTML 通过相对路径引用 skill 字库，移动文件时一并带上依赖，单文件离线对外分享可用 PPTX 或 PDF。

```sh
scripts/workpill weights --text '全国人均年饮用杯数' --data '28.57 杯' --pptx 对照.pptx --html 对照.html
scripts/workpill fonts analyze 原稿.pptx --json 用字.json
scripts/workpill fonts embed 原稿.pptx 完整版.pptx
scripts/workpill fonts verify 完整版.pptx --json 核验.json
scripts/workpill fonts embed 原稿.pptx 放映版.pptx --subset
```

`analyze` 输出按内容部件和字体汇总的实际文字，以及主题、母版、版式、图表和备注里的字体声明。导出默认把匹配到的字库文件完整嵌入并检查实际用字，遇到缺字先报告，替换相应文本字体后再导出。现有文档中已经嵌入的外部字形保留，库外未嵌字列于 `external_not_embedded`，由项目提供获准嵌入的资源或改用合适的库内字体。当前工具覆盖普通 DrawingML 文字、表格和常见图表。SmartArt、公式、图片内文字及第三方对象仍需按最终画面检查。

仅在明确要求减小放映文件时选择 `--subset`。它保留本稿已用字符并处理字形依赖；图表数据可变、用字无法穷举或字体禁止裁切时使用整个字形文件。新输入的字可能不在子集中。协作编辑默认全量嵌入。输入始终采用单独输出路径，校验成功后才替换交付文件。

核验从 PPTX 清单沿关系找到实际字体数据，核对文件类型、原始轮廓字节、许可和字符覆盖。对已有但未纳入库的字体，记录是否已嵌入。目标设备的显示与编辑效果由用户验收。用户明确委托代测字体兼容性时，可在未安装指定字体的 PowerPoint 环境中导出 PDF，比较实际字形，或输入原稿未用的汉字后保存重开。只报告实际验证的软件和系统。上游依据见 [Adobe 静态字重目录](https://github.com/adobe-fonts/source-han-sans/tree/release/OTF/SimplifiedChinese)、[微软 Office 字体嵌入说明](https://support.microsoft.com/en-us/office/fonts/benefits-of-embedding-custom-fonts)。
