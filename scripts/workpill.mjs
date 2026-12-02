#!/usr/bin/env node
// Shared by desktop hosts, the source checkout, and imported WorkBuddy packages.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const win = process.platform === 'win32';
const cache = path.join(
  process.env.WORKPILL_HOME || path.join(os.homedir(), '.workpill'),
  'runtime'
);
const bundled =
  process.env.WORKPILL_RUNTIME ||
  path.join(
    os.homedir(),
    '.cache/codex-runtimes/codex-primary-runtime/dependencies'
  );
const env = { ...process.env, PYTHONDONTWRITEBYTECODE: '1', PYTHONUTF8: '1' };
const requirements = [
  'python-pptx==1.0.2',
  'pypdfium2==5.13.0',
  'Pillow==13.0.0',
  'lxml==6.1.1'
];
const imports =
  'import sys, pptx, PIL, lxml.etree, pypdfium2; assert sys.version_info >= (3,10)';
const deps = JSON.parse(
  fs.readFileSync(path.join(root, 'package.json'))
).dependencies;
const runtimeKey = createHash('sha256')
  .update(JSON.stringify([deps, requirements]))
  .digest('hex')
  .slice(0, 12);
const machine = path.join(
  cache,
  process.platform + '-' + process.arch,
  runtimeKey
);
const fonts = path.join(root, 'assets/fonts');
const faces = JSON.parse(
  fs.readFileSync(path.join(fonts, 'catalog.json'))
).faces;
const releaseFile = path.join(root, 'workpill-release.json');
const release = fs.existsSync(releaseFile)
  ? JSON.parse(fs.readFileSync(releaseFile))
  : {};
function call(exe, args, options = {}) {
  return spawnSync(exe, args, { env, encoding: 'utf8', ...options });
}
function run(exe, args) {
  const p = call(exe, args, { stdio: 'inherit' });
  if (p.error || p.status !== 0)
    throw Error(
      '命令失败 ' +
        [exe, ...args].join(' ') +
        ' ' +
        (p.error?.message || p.status || p.signal)
    );
}
function npm(args) {
  const dirs = [
    path.dirname(process.execPath),
    ...(env.PATH || env.Path || '').split(path.delimiter)
  ];
  const candidates = [
    env.npm_execpath,
    ...dirs.flatMap((d) => [
      path.join(d, 'node_modules/npm/bin/npm-cli.js'),
      path.resolve(d, '../lib/node_modules/npm/bin/npm-cli.js'),
      path.join(d, 'npm')
    ])
  ];
  for (const f of candidates.filter(Boolean)) {
    if (!fs.existsSync(f)) continue;
    if (path.basename(fs.realpathSync(f)) === 'npm-cli.js')
      return run(process.execPath, [f, ...args]);
  }
  if (!win) return run('npm', args);
  throw Error('找不到 npm-cli.js。请安装带 npm 的 Node.js，再重试。');
}
function cachedDir(dest, create) {
  if (fs.existsSync(dest)) return;
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  const stage = fs.mkdtempSync(dest + '.tmp-');
  try {
    create(stage);
    try {
      fs.renameSync(stage, dest);
    } catch (e) {
      if (!fs.existsSync(dest)) throw e;
    }
  } finally {
    fs.rmSync(stage, { recursive: true, force: true });
  }
}
const venvPython = (d) =>
  path.join(d, win ? 'Scripts/python.exe' : 'bin/python');
function python(prepare) {
  const userPython = env.WORKPILL_PYTHON;
  const destinations = [
    userPython,
    venvPython(path.join(machine, 'python')),
    path.join(bundled, 'python/bin/python3'),
    'python3',
    'python'
  ].filter(Boolean);
  const good = destinations.find((p) => call(p, ['-c', imports]).status === 0);
  if (good) return good;
  if (!prepare) return null;
  const base = destinations.find(
    (p) =>
      call(p, ['-c', 'import sys; assert sys.version_info >= (3,10)'])
        .status === 0
  );
  const dest = path.join(machine, 'python');
  cachedDir(dest, (stage) => {
    if (base) run(base, ['-m', 'venv', stage]);
    else if (call('uv', ['--version']).status === 0)
      run('uv', ['venv', '--seed', '--python', '3.12', stage]);
    else
      throw Error(
        '需要 Python 3.10+ 或 uv。安装其中一个后重试，依赖会自动准备。'
      );
    run(venvPython(stage), [
      '-m',
      'pip',
      'install',
      '--disable-pip-version-check',
      ...requirements
    ]);
    run(venvPython(stage), ['-c', imports]);
  });
  return venvPython(dest);
}
function nodeTools(prepare) {
  const dest = path.join(machine, 'node');
  const dirs = [
    path.join(root, 'node_modules'),
    path.join(dest, 'node_modules'),
    env.NODE_PATH,
    path.join(bundled, 'node/node_modules')
  ].filter(Boolean);
  env.NODE_PATH = dirs.join(path.delimiter);
  // Playwright exports its manifest rather than a CLI subpath.
  const inspect = () =>
    call(
      process.execPath,
      [
        '-e',
        "require('pptxgenjs');require('pdf-lib');console.log(require.resolve('playwright/package.json'))"
      ],
      { cwd: root }
    );
  let p = inspect();
  if (p.status !== 0 && prepare) {
    cachedDir(dest, (stage) => {
      fs.writeFileSync(
        path.join(stage, 'package.json'),
        JSON.stringify({ private: true, dependencies: deps })
      );
      npm([
        'install',
        '--prefix',
        stage,
        '--ignore-scripts',
        '--no-fund',
        '--no-audit'
      ]);
    });
    p = inspect();
  }
  return p.status === 0
    ? path.join(path.dirname(p.stdout.trim()), 'cli.js')
    : null;
}
function checkBrowser() {
  const script =
    "require('playwright').chromium.launch({headless:true}).then(b=>b.close()).catch(e=>{ console.error(e.message);process.exit(1) })";
  return call(process.execPath, ['-e', script], { cwd: root });
}
const hash = (f) =>
  createHash('sha256').update(fs.readFileSync(f)).digest('hex');
function ensureFonts() {
  const missing = faces.filter((f) => !fs.existsSync(path.join(fonts, f.file)));
  if (!missing.length) return;
  if (!release.fontPackage)
    throw Error('开发版字库缺少文件 ' + missing[0].file);
  const dest = path.join(cache, 'fonts', release.fontVersion);
  const installed = (d) => path.join(d, 'node_modules/@workpill/ppt-fonts');
  cachedDir(dest, (stage) => {
    npm([
      'install',
      '--prefix',
      stage,
      '--no-save',
      '--ignore-scripts',
      '--no-audit',
      '--no-fund',
      env.WORKPILL_FONT_PACKAGE || release.fontPackage
    ]);
    for (const f of faces)
      if (hash(path.join(installed(stage), f.file)) !== f.sha256)
        throw Error('字体包校验失败 ' + f.file);
  });
  for (const f of missing) {
    const src = path.join(installed(dest), f.file),
      target = path.join(fonts, f.file);
    if (hash(src) !== f.sha256) throw Error('缓存字库校验失败 ' + f.file);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    try {
      fs.linkSync(src, target);
    } catch (e) {
      if (e.code !== 'EEXIST') {
        const temp = fs.mkdtempSync(path.join(path.dirname(target), '.font-'));
        try {
          const staged = path.join(temp, 'font');
          fs.copyFileSync(src, staged);
          if (!fs.existsSync(target)) fs.renameSync(staged, target);
        } finally {
          fs.rmSync(temp, { recursive: true, force: true });
        }
      }
    }
  }
}
function main() {
  let [cmd, ...args] = process.argv.slice(2);
  if (cmd === 'doctor') {
    const py = python(false),
      tools = nodeTools(false);
    const found = faces.filter(
      (f) =>
        fs.existsSync(path.join(fonts, f.file)) &&
        hash(path.join(fonts, f.file)) === f.sha256
    ).length;
    const browser = tools && checkBrowser().status === 0;
    console.log(
      'Python 依赖',
      py || '待准备',
      '\nNode 导出依赖',
      tools || '待准备',
      '\n无头 Chromium',
      browser ? '就绪' : '待准备',
      '\n字体',
      found + '/' + faces.length
    );
    process.exitCode = py && tools && browser && found === faces.length ? 0 : 2;
    return;
  }
  if (cmd === 'build') {
    if (args.length < 3)
      throw Error('用法 workpill build 代表页.json {pdf|pptx} HTML源 -o 输出');
    const manifest = args.shift();
    args.push('--review', manifest);
    cmd = 'export';
  }
  if (
    ![
      'prepare',
      'view',
      'review',
      'proof',
      'deliver',
      'fonts',
      'weights',
      'export'
    ].includes(cmd)
  )
    throw Error(
      '用法 workpill {prepare|doctor|review|build|proof|deliver|view|export|fonts|weights} …'
    );
  const py = python(true);
  if (
    !args.includes('--help') &&
    (['prepare', 'weights', 'fonts'].includes(cmd) ||
      (cmd === 'export' && args[0] !== 'preview') ||
      (cmd === 'view' && args.some((a) => path.basename(a) === '参考库.html')))
  )
    ensureFonts();
  if (
    cmd === 'prepare' ||
    (cmd === 'export' &&
      !args.includes('--help') &&
      ['pdf', 'pptx'].includes(args[0]))
  ) {
    const cli = nodeTools(true);
    if (!cli) throw Error('缺少 Playwright、pdf-lib 或 PptxGenJS');
    if (
      !args.some(
        (a) =>
          a === '--external-renderer' || a.startsWith('--external-renderer=')
      )
    ) {
      let probe = checkBrowser();
      if (
        probe.status !== 0 &&
        /executable doesn't exist/i.test(probe.stderr || '')
      ) {
        run(process.execPath, [cli, 'install', 'chromium', '--only-shell']);
        probe = checkBrowser();
      }
      if (probe.status !== 0)
        throw Error(
          'Chromium 无法启动：' +
            (probe.stderr || probe.error?.message || '').slice(0, 1500)
        );
    }
  }
  if (cmd === 'prepare') {
    console.log('制作环境就绪');
    return;
  }
  const p = call(py, [path.join(root, 'scripts', cmd + '.py'), ...args], {
    stdio: 'inherit'
  });
  if (p.error) throw p.error;
  process.exitCode = p.status ?? 1;
}
try {
  main();
} catch (e) {
  console.error(e.message);
  process.exitCode = 1;
}
