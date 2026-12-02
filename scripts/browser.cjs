// Browser-side measurements shared by HTML, PDF and PowerPoint production.
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');
const { PDFDocument } = require('pdf-lib');
const PptxGenJS = require('pptxgenjs');
const structuredSlide = require('./html2pptx.cjs');
const renderedDOM = require('./rendered-dom.cjs');

async function launch(externalRenderer) {
  // A command-line export uses a headless renderer. The agent opens the visible panel.
  if (externalRenderer === 'custom') {
    if (!process.env.WORKPILL_CHROMIUM) throw new Error('自选渲染器需要 WORKPILL_CHROMIUM 可执行路径');
    return chromium.launch({executablePath: process.env.WORKPILL_CHROMIUM, headless: true});
  }
  if (externalRenderer) {
    return chromium.launch({channel: externalRenderer, headless: true});
  }
  try {
    return await chromium.launch({headless: true});
  } catch (error) {
    throw new Error('后台渲染器不可用：' + String(error.message).split('\n')[0] +
      '。先检查 agent 内置浏览器能否完成此操作；确实不可用时才为本次导出指定 --external-renderer。');
  }
}

function registerFaces(entries) {
  for (const el of document.querySelectorAll('*')) {
    const cs = getComputedStyle(el);
    const family = cs.fontFamily.split(',')[0].replace(/["']/g,'').trim();
    const key = family.toLowerCase();
    const options = entries.filter(f => f.aliases.some(name => name.toLowerCase() === key));
    if (!options.length) {
      el.style.setProperty('--workpill-office', family);
      el.style.setProperty('--workpill-bold', parseInt(cs.fontWeight,10) >= 600 ? '1':'0');
      continue;
    }
    const weight = parseInt(cs.fontWeight, 10);
    const face = options.reduce((best, f) => Math.abs(f.weight - weight) < Math.abs(best.weight - weight) ? f : best);
    el.style.setProperty('--workpill-office', face.office);
    el.style.setProperty('--workpill-bold', face.slot.startsWith('bold') ? '1':'0');
  }
}

function nativeObjects(root) {
  const used = new Set();
  return Array.from(root.querySelectorAll('[data-pptx-chart],[data-pptx-table]'), (el, i) => {
    el.id ||= 'workpill-native-' + i;
    if (used.has(el.id)) throw new Error('重复的原生对象 id: ' + el.id);
    used.add(el.id);
    const box = el.getBoundingClientRect();
    if (!box.width || !box.height) throw new Error('原生对象没有可见区域: ' + el.id);
    const font = getComputedStyle(el).getPropertyValue('--workpill-office').trim() || getComputedStyle(el).fontFamily.split(',')[0].replace(/["']/g,'').trim();
    if (el.hasAttribute('data-pptx-chart')) {
      const {type, categories, series} = JSON.parse(el.dataset.pptxChart);
      if (!['column','bar','line','pie'].includes(type) || !categories?.length ||
          !series?.length || (type === 'pie' && series.length !== 1) ||
          !series.every(s => typeof s.name === 'string' && Array.isArray(s.values) &&
                              s.values.length === categories.length && s.values.every(Number.isFinite))) {
        throw new Error('图表数据、类型或系列长度无效: ' + el.id);
      }
      return {id:el.id, kind:'chart', type, categories:categories.map(String), series, font};
    }
    if (el.tagName !== 'TABLE') throw new Error('data-pptx-table 需放在 table 上');
    const rows = Array.from(el.rows, r => Array.from(r.cells, c => {
      if (c.rowSpan !== 1 || c.colSpan !== 1) throw new Error('可编辑表暂不支持合并单元格');
      return c.innerText;
    }));
    if (!rows.length || !rows[0].length || rows.some(r => r.length !== rows[0].length)) {
      throw new Error('可编辑表需有等长的行');
    }
    return {id:el.id, kind:'table', rows, font};
  });
}

function addNative(slide, box, spec) {
  const opts = {x:box.x,y:box.y,w:box.w,h:box.h};
  if (spec.kind === 'table') {
    slide.addTable(spec.rows, {...opts, fontFace:spec.font, autoPage:false,
                              border:{type:'solid',color:'CCCCCC',pt:0.5}});
    return;
  }
  const data = spec.series.map(s => ({name:s.name, labels:spec.categories, values:s.values}));
  const type = ['bar','column'].includes(spec.type) ? 'bar' : spec.type;
  slide.addChart(type, data, {...opts, barDir:spec.type === 'bar' ? 'bar' : 'col',
                             catAxisLabelFontFace:spec.font, valAxisLabelFontFace:spec.font, dataLabelFontFace:spec.font,
                             legendFontFace:spec.font, showLegend:spec.series.length > 1});
}

async function main() {
  const cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const browser = await launch(cfg.external_renderer);
  const measured = [], refs = [];
  const deck = new PptxGenJS();
  deck.layout = 'LAYOUT_WIDE';
  const pdf = await PDFDocument.create();
  try {
    for (const [fi, html] of cfg.files.entries()) {
      const page = await browser.newPage({viewport:{width:cfg.width,height:cfg.height}});
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      await page.goto(pathToFileURL(html).href, {waitUntil:'load'});
      await page.evaluate(async () => {
        await document.fonts.ready;
        for (const img of document.images) if (img.src) await img.decode();
        if ([...document.fonts].some(font => font.status === 'error')) throw new Error('页面字体加载失败');
      });
      if (errors.length) throw new Error(html + ': ' + errors.join(', '));
      await page.evaluate(registerFaces,cfg.faces);
      if (cfg.mode === 'structured' && fi === 0) {
        const family = await page.evaluate(() => getComputedStyle(document.body).getPropertyValue('--workpill-office').trim());
        deck.theme = {headFontFace:family, bodyFontFace:family, lang:'zh-CN'};
      }
      const pages = page.locator(cfg.selector || 'body');
      const n = await pages.count();
      if (!n) throw new Error(html + ': 找不到幻灯片元素');
      if (cfg.mode === 'structured' && (n !== 1 || cfg.selector)) {
        throw new Error('结构化路线每个 HTML 一页，使用 body 作为画布');
      }
      for (let i = 0; i < n; i++) {
        const part = pages.nth(i);
        const rect = await part.boundingBox();
        if (!rect || rect.width < 1 || rect.height < 1) throw new Error(html + ': 隐藏页需先展开');
        if (cfg.mode === 'pdf') {
          // Isolate this slide in a separate frame so screen styles, images and
          // CSS are preserved and no neighbouring slide can leak into the PDF.
          const printPage = await browser.newPage({viewport:{width:cfg.width,height:cfg.height}});
          try {
            await printPage.goto(pathToFileURL(html).href, {waitUntil:'load'});
            await printPage.emulateMedia({media:'screen'});
            await printPage.locator(cfg.selector || 'body').nth(i).evaluate(el => {
              let cur = el;
              while (cur && cur !== document.documentElement) {
                for (const sib of cur.parentElement.children) {
                  if (sib !== cur && sib.tagName !== 'HEAD') sib.style.setProperty('display','none','important');
                }
                cur = cur.parentElement;
              }
              for (const node of [document.documentElement, document.body, el]) {
                node.style.setProperty('margin','0','important');
              }
              el.style.setProperty('position','relative','important');
              el.style.setProperty('inset','auto','important');
              el.style.setProperty('transform','none','important');
            });
            await printPage.evaluate(() => document.fonts.ready);
            const b = await printPage.pdf({width:rect.width+'px',height:rect.height+'px',printBackground:true});
            const one = await PDFDocument.load(b);
            if (one.getPageCount() !== 1) throw new Error(html + ': 一页产生多页 PDF，请核对固定画布');
            pdf.addPage((await pdf.copyPages(one,[0]))[0]);
          } finally { await printPage.close(); }
          continue;
        }
        const native = await part.evaluate(nativeObjects);
        if (cfg.mode === 'structured') {
          const extracted = await structuredSlide(html, deck, {page});
          for (const spec of native) {
            const box = extracted.placeholders.find(p => p.id === spec.id);
            if (!box) throw new Error('缺少原生对象位置: ' + spec.id);
            addNative(extracted.slide, box, spec);
          }
          const text = await part.evaluate(el => {
            const widgets = [...el.querySelectorAll('[data-pptx-chart],[data-pptx-table]')];
            widgets.forEach(x => x.style.setProperty('display','none','important'));
            return el.innerText;
          });
          refs.push(text);
        } else {
          const slide = await part.evaluate(renderedDOM);
          slide.native = native;
          for (let j = 0; j < slide.els.length; j++) {
            const item = slide.els[j];
            if (!['img','svg'].includes(item.kind)) continue;
            const selector = item.kind === 'svg' ? item.tagName : 'img';
            const el = part.locator(selector).nth(item.seq);
            const file = path.join(cfg.temp, [fi,i,j].join('-') + '.png');
            await el.screenshot({path:file, omitBackground:true, animations:'disabled'});
            item.file = file;
            item.radius = 0;
          }
          refs.push(slide.ref);
          measured.push(slide);
        }
      }
      await page.close();
    }
  } finally { await browser.close(); }
  if (cfg.mode === 'structured') await deck.writeFile({fileName:cfg.output});
  if (cfg.mode === 'pdf') fs.writeFileSync(cfg.output, await pdf.save());
  fs.writeFileSync(cfg.result, JSON.stringify({pages:measured,refs},null,2));
}
main().catch(e => { console.error(e.message); process.exitCode=1; });
