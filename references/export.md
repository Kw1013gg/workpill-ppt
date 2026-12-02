# HTML、PDF 和可编辑 PPTX

新设计的全稿走[代表页确认与交付面板](panels.md)。下列基础转换用于单次机械操作或样稿渲染，已有选型的 HTML 全稿用 `workpill build 清单.json pptx …`；原生 PPTX 改版同样先检查选型。以下命令在 skill 根目录运行。脚本始终处理指定的本地文件。把逐页源稿放在项目的 slides/ 子目录，文件名用 01、02 等前缀明确顺序。概览和交付件放在该目录外。若中途失败，先前的输出文件会保留。

## 样页渲染、机械导出与已批准全稿

```sh
python scripts/export.py preview 项目/slides -o 项目/index.html --width 1280 --height 720
python scripts/export.py pdf 项目/slides -o 项目/演示.pdf --width 1280 --height 720
python scripts/export.py pptx 项目/slides -o 项目/演示.pptx --route structured
python scripts/export.py pptx 项目/现有稿.html -o 项目/套版.pptx --route rendered --selector '.slide' --template 项目/客户模板.pptx
```

- **概览和 PDF**。每张独立 HTML 共用同一画布尺寸。浏览器外壳支持缩放、键盘与整套概览，单 HTML 的多页 PDF 传 `--selector`。生成的概览引用源页，移动或分发时一起带上页面、CSS、图片和所用字体。PDF 根据 HTML 实际页面尺寸打印，检查每张只输出一页。由最终 PPTX 导出的校样 PDF 更适合核验收件人看到的真实版面。
- **从头做的可编辑稿**。选 `structured`，每个文件的 body 固定为 1280×720 CSS 像素（960×540 pt），与 PowerPoint 宽屏物理尺寸一致。正文放 p、h1–h6 或列表标签，背景和边框放外层 div。图像用 img，复杂 CSS 可转到视觉路线。任意一张无效，整次导出返回失败。常规页面文本、形状、图片及带标记的表格和图表会生成原生可编辑对象。
- **已有视觉稿、客户母版**。选 `rendered`，脚本从实际浏览器布局提取文本、形状和图片；SVG、canvas 按画面保存。可以给一份普通单页 HTML、一个逐页目录或一个含多个页元素的 HTML。多页使用一个能返回每个完整独立页面的选择器，各页需可测量。页面有 JS 外壳时，使用展开的内容页或原先的逐页目录。幻灯片宽高比与客户模板需一致。主题、母版、版式、未绑定的模板占位符保留；导出的新文件替换了模板自带样例页。
- **样张与演示外壳**。参考库提供[HTML 单页及缩略图](specimens.md)，用于比较构图和叙事。`assets/deck_stage.js` 支持跨页交互，`assets/deck_index.html` 生成概览。这两个文件、S01–S20 样张及总览图来自 huashu-design，`scripts/html2pptx.cjs` 也基于该项目的转换器适配。[上游 MIT 许可证](../assets/deck-specimens/HUASHU-DESIGN-LICENSE.txt)

## 原生导出与应用授权

“给我可下载的 PPTX”走上述文件导出，直接提供成品链接。需要面板校样时，优先用已有后台工具渲染，例如用 LibreOffice 从成品 PPTX 导出 PDF，并在交付时注明实际来源。只有用户指定 PowerPoint、WPS 原生导出，或所需导出效果确实依赖该应用时，才调用桌面软件。

- **通过 Computer Use 原生导出。** 调用前在聊天里说清应用、源文件、输出和用途，例如“这一步会用 PowerPoint 打开《方案.pptx》，导出《方案.pdf》。”让 Codex 使用现有应用授权。如果弹出该应用的首次授权框，由用户选择「始终允许」来保存决定，后续任务由 Codex 自动复用。PowerPoint 和 WPS 分别授权。权限以宿主为准，用户可以在「设置 → Computer Use」撤销。[Codex 应用授权说明](https://learn.chatgpt.com/docs/computer-use#permissions-and-approvals)
- **辨认其他弹窗。** AppleScript 控制应用走 macOS「隐私与安全性 → 自动化」。如果弹窗请求文件访问，说明发起请求的应用和具体文件。如果是 Codex 命令审批，说明要运行的操作。各自按实际提示处理。[macOS 自动化权限说明](https://support.apple.com/en-hk/guide/mac-help/mchl108e1718/mac)
- **授权不可用时。** 若宿主仅提供本次允许，如实说明有效范围。若用户拒绝，停止该应用操作，交付已生成的 PPTX，并说明哪项原生导出尚未完成。后续只有用户明确委托核验时，才使用已授权应用检查成品。

## 字重、图表和客户版式

在 HTML 中用 `@font-face` 注册与 `assets/fonts/fonts.css` 相同的字体文件和字重，使用本次项目实际的 font-family 与 font-weight。离线项目可复制所用字重和对应 CSS。模板现有字体按其许可使用。导出器按字体清单将浏览器字重对应到实际 Office face 和字形槽位。两条路线都在生成文件后核对页数及逐页可见正文字符，调用 `fonts.py embed` 和 `fonts.py verify`，最后替换输出。内部排查可使用 `--unembedded` 导出待处理的中间稿。导出时核对图片和原生数据，用户可在目标软件中查看最终排版。

给客户母版设置 `--layout "内页"` 指定默认版式，或在单个页元素上写 `data-pptx-layout="封面"`。版式名按模板原名匹配。要继承并填充具体的文本占位符，在标题或正文标签上写 `data-pptx-placeholder="0"`，数字取自目标版式的占位符 idx。占位符位置跟随版式；其他文字按 HTML 布局放置。不要在 HTML 再画一遍母版已有的固定页脚或品牌图标。默认会保留排版来自客户版式的形状。

需要让同事改数字时，给图表的可见图形或其容器设置数据，给真正的数据表加标记。下例的 SVG 是 HTML 预览原图，导出时用同一组数据生成 PowerPoint 图表和内嵌工作簿。

```html
<figure style="width:500px;height:260px" data-pptx-chart='{"type":"column","categories":["2024","2025"],"series":[{"name":"年饮用杯数","values":[22.24,28.57]}]}'>
  <!-- 此处绘制同一数据的 SVG、canvas 或其他 HTML 表现 -->
</figure>
<table data-pptx-table>
  <tr><th>年度</th><th>人均杯数</th></tr>
  <tr><td>2025</td><td>28.57</td></tr>
</table>
```

图表支持柱、条、折线、饼图，对应 column、bar、line、pie。数值必须是数字，同一系列与分类等长，饼图取一个系列。使用规则表格并保留真实行列。原生图表与表格使用 PowerPoint 的可编辑格式，需在最终文件中核对主题配色和可见内容；项目要求精准复刻复杂图表时，按正式图表单独设置主题和样式。编辑现有 PPTX 时直接改它的原生对象，用 `fonts.py embed` 和 `verify` 收尾，保持已有图表、表格、工作簿和备注。

## 运行环境

使用 Python 3、python-pptx、Pillow、lxml；PDF 看样与面板使用 pypdfium2；字体工具另见字体手册。Node 使用 Playwright、PptxGenJS、pdf-lib（见 package.json）。Codex 桌面环境可用 `load_workspace_dependencies` 返回的 Python；普通环境安装上述依赖，Node 可执行 `npm install`。脚本优先读取现有 Node 依赖，也可指定 NODE_PATH。查看参考、展示样页和交付成品分别按[面板手册](panels.md)执行。HTML 转 PDF 或 PPTX 的命令行脚本使用 Playwright 随附的无头渲染器提取页面尺寸或打印文件。它与展示给用户的面板分别运行。默认不会自动调用系统 Chrome、Edge 或环境变量指定的浏览器。若后台渲染失败，先确认 agent 内置浏览器能否完成所需的打印或测量；只有该项操作确实不可用时，才为当次命令传入 `--external-renderer chrome` 或 `--external-renderer msedge`。使用指定可执行文件须显式传 `--external-renderer custom` 并设置 `WORKPILL_CHROMIUM`。在交付中说明实际使用的工具，不需要为日常预览改变系统浏览器或安装新软件。
