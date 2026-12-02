module.exports = (pg) => {
  const INLINE = ['em','b','i','strong','span','small','br','sup','sub','a','code','mark'];
  const px = v => parseFloat(v) || 0;

  // 把一段节点拆成 runs（每段连续同样式的文字一个 run）。
  //
  // ⚠️ 必须在这里做 HTML 的空白折叠。源码里的换行和缩进会变成真实的文本节点，
  // 浏览器按 white-space:normal 折叠掉（连续空白→一个空格，行首行尾丢弃），
  // 但 PPTX 没有这套规则——原样搬过去，那个 \n 在 PowerPoint 里就是一个真换行，
  // 会把后面的内容整段推到下一行去压住别的元素。
  const runsOf = (nodes, op) => {
    const out = [];
    let atLineStart = true, pendingSpace = false;
    const push = (node, styleEl) => {
      let t = node.textContent;
      if (!t) return;
      t = t.replace(/\s+/g, ' ');
      if (t === ' ') { if (!atLineStart) pendingSpace = true; return; }
      if (atLineStart) t = t.replace(/^ /, '');
      if (pendingSpace && !t.startsWith(' ')) t = ' ' + t;
      pendingSpace = false;
      if (!t) return;
      atLineStart = false;
      const cs = getComputedStyle(styleEl);
      // text-transform 只改渲染不改 textContent，要自己套一遍，否则大写标签会变回源码大小写
      const tt = cs.textTransform;
      if (tt === 'uppercase') t = t.toUpperCase();
      else if (tt === 'lowercase') t = t.toLowerCase();
      else if (tt === 'capitalize') t = t.replace(/(^|\s)(\S)/g, (_, a, b) => a + b.toUpperCase());
      out.push({
        t, op, fs: px(cs.fontSize), fw: cs.getPropertyValue('--workpill-bold').trim() === '1' ? 700 : (cs.getPropertyValue('--workpill-bold').trim() === '0' ? 400 : cs.fontWeight), color: cs.color, family: cs.getPropertyValue('--workpill-office').trim() || cs.fontFamily.split(',')[0].trim().replace(/^[\x22\x27]|[\x22\x27]$/g, ''),
        ls: cs.letterSpacing === 'normal' ? 0 : px(cs.letterSpacing),
        italic: cs.fontStyle === 'italic',
        under: cs.textDecorationLine.includes('underline'),
      });
    };
    const collect = n => {
      if (n.nodeType === 3) push(n, n.parentElement);
      else if (n.tagName?.toLowerCase() === 'br') {
        out.push({br: true}); atLineStart = true; pendingSpace = false;
      } else if (n.nodeType === 1 && getComputedStyle(n).display !== 'none') {
        for (const child of n.childNodes) collect(child);
      }
    };
    nodes.forEach(collect);
    for (let i = out.length - 1; i >= 0 && !out[i].br; i--) {
      if (out[i].t) { out[i].t = out[i].t.replace(/ $/, ''); break; }
    }
    return out.filter(r => r.br || r.t);
  };

  // 量一组节点占的位置和行数。
  // 数行数不能拿每个矩形的 top 去重——同一行里字号不同的 run（一个 132px 的数字挨着
  // 62px 的说明）基线对齐、顶边却差一大截，会被当成两行。按 y 区间是否重叠来聚类。
  const measure = (nodes) => {
    const rng = document.createRange();
    rng.setStartBefore(nodes[0]);
    rng.setEndAfter(nodes[nodes.length - 1]);
    const bb = rng.getBoundingClientRect();
    const rects = [...rng.getClientRects()]
                    .filter(q => q.width > 0.5 && q.height > 0.5)
                    .sort((a, b) => a.top - b.top);
    const rows = [];
    for (const q of rects) {
      const last = rows[rows.length - 1];
      if (last && q.top < last.bottom - 2) last.bottom = Math.max(last.bottom, q.bottom);
      else rows.push({top: q.top, bottom: q.bottom});
    }
    return {bb, lines: Math.max(1, rows.length)};
  };


    const pb = pg.getBoundingClientRect();
    const out = [];

    // 一组相邻节点 → 一个文本元素。own=true 表示这是「块级子元素之间的裸文字」，
    // 位置要用文字自己的包围盒，不能套容器的 x/w（否则会盖到旁边的图标上）。
    const emitText = (el, cs, base, g, op, own) => {
      const nodes = g.filter(n => n.nodeType !== 3 || n.textContent.trim());
      if (!nodes.length) return;
      const {bb, lines} = measure(nodes);
      if (!bb.height) return;
      const rs = runsOf(g, op);
      if (!rs.length) return;
      const fsMax = Math.max(px(cs.fontSize), ...rs.filter(r => !r.br).map(r => r.fs));
      out.push({
        tag: base.tag, cls: base.cls, kind: 'text', placeholder:el.dataset.pptxPlaceholder,
        // x/w 用容器的：居中的段落要靠容器宽度维持居中语义，
        // 用段落自己收缩后的宽度会在换字体后左右飘。
        x: own ? bb.left - pb.left : base.x, w: own ? bb.width : base.w,
        y: bb.top - pb.top, h: bb.height,
        fs: px(cs.fontSize), fsMax, fw: cs.fontWeight, color: cs.color,
        ls: cs.letterSpacing === 'normal' ? 0 : px(cs.letterSpacing),
        ta: own ? 'left' : cs.textAlign,
        lhEff: bb.height / lines, lines,
        wrap: lines > 1,
        runs: rs,
      });
    };

    // op：祖先链上 opacity 的累乘（CSS 的 opacity 会作用到整棵子树）
    const walk = (el, parentOp = 1) => {
      const cs = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      const tag = el.tagName.toLowerCase();
      const op = parentOp * (parseFloat(cs.opacity) || 0);
      if (cs.display === 'none' || cs.visibility === 'hidden' || op === 0) return;

      const cls = (typeof el.className === 'string' ? el.className : '');
      const base = {tag, cls, x: r.left - pb.left, y: r.top - pb.top, w: r.width, h: r.height};

      if (el.hasAttribute('data-pptx-chart') || el.hasAttribute('data-pptx-table')) {
        out.push({...base, kind:'native', id:el.id});
        return;
      }
      if (tag === 'img') {
        out.push({...base, kind: 'img', src: el.getAttribute('src'), seq: [...pg.querySelectorAll('img')].indexOf(el),
                  radius: px(cs.borderRadius), shadow: cs.boxShadow});
        return;
      }
      if (tag === 'svg' || tag === 'canvas') {
        const seq = [...pg.querySelectorAll(tag)].indexOf(el);
        out.push({...base, kind: 'svg', seq, tagName: tag});
        return;
      }

      const hasText = el.innerText && el.innerText.trim().length > 0;
      const onlyInline = [...el.children].every(c => INLINE.includes(c.tagName.toLowerCase()));

      const bg = cs.backgroundColor;
      const painted = (bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent');
      const bdw = px(cs.borderTopWidth);
      if (painted || bdw > 0) {          // 背景/描边先出矩形，画在文字之下
        out.push({...base, kind: 'shape', bg, bdw, bdc: cs.borderTopColor, op,
                  radius: px(cs.borderRadius), shadow: cs.boxShadow, rot: 0});
      }

      if (hasText && onlyInline) {
        // 按 <br> 分段，每段单独出一个文本框。
        //
        // 为什么不整块出一个框：PowerPoint 的行距是段落级的，而视觉稿经常把不同字号的行
        // 放进同一个 div。整块套一个行距，小字那几行会被撑开、大字那行会被压，
        // 实测会出现相邻两行直接叠在一起。分段之后每段用自己的实际行高，就不会互相牵连。
        if (el.hasAttribute('data-pptx-placeholder')) {
          emitText(el, cs, base, [...el.childNodes], op, false);
          return;
        }
        const groups = [[]];
        for (const n of el.childNodes) {
          if (n.nodeType === 1 && n.tagName.toLowerCase() === 'br') groups.push([]);
          else groups[groups.length - 1].push(n);
        }
        for (const g of groups) emitText(el, cs, base, g, op, false);

        // 行内的纯装饰色块（压在字上的删除线、高亮条）不能跟着文字被吞掉，
        // 单独出形状，且要画在文字之上。
        for (const c of el.children) {
          const ccs = getComputedStyle(c);
          const cbg = ccs.backgroundColor;
          if (c.textContent.trim() === '' &&
              cbg !== 'rgba(0, 0, 0, 0)' && cbg !== 'transparent') {
            const cr = c.getBoundingClientRect();
            let rot = 0;
            const m = ccs.transform.match(/matrix\(([^)]+)\)/);
            if (m) {
              const [a, b] = m[1].split(',').map(parseFloat);
              rot = Math.round(Math.atan2(b, a) * 180 / Math.PI * 10) / 10;
            }
            out.push({tag: c.tagName.toLowerCase(), cls: '', kind: 'shape',
                      x: cr.left - pb.left, y: cr.top - pb.top, w: cr.width, h: cr.height,
                      bg: cbg, bdw: px(ccs.borderTopWidth), bdc: ccs.borderTopColor,
                      radius: px(ccs.borderRadius), shadow: ccs.boxShadow, rot});
          }
        }
        return;
      }
      // 混合内容：既有非行内子元素（svg/div…）又有裸文字。el.children 看不到文本节点，
      // 必须按 childNodes 走，否则裸文字被静默丢掉（issue #56）。
      let run = [];
      const flush = () => { emitText(el, cs, base, run, op, true); run = []; };
      for (const n of el.childNodes) {
        if (n.nodeType === 3) run.push(n);
        else if (n.nodeType === 1) { flush(); walk(n, op); }
      }
      flush();
    };

    for (const c of pg.children) walk(c);
    // ref：浏览器自己渲染出来的 innerText。它不经过上面任何一行提取逻辑，
    // 是校验丢字时唯一独立的对照源（已含 text-transform）。
    // svg/canvas 整块截成图片，里面的字本来就不进文本框，对照时先把它们藏掉。
    const hid = [...pg.querySelectorAll('svg,canvas,[data-pptx-chart],[data-pptx-table]')].map(n => [n, n.style.display]);
    hid.forEach(([n]) => { n.style.display = 'none'; });
    const ref = pg.innerText;
    hid.forEach(([n, d]) => { n.style.display = d; });
    return {w: pb.width, h: pb.height, background:getComputedStyle(pg).backgroundColor, layout:pg.dataset.pptxLayout, els: out, ref};

};
