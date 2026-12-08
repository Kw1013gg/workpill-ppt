#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import { parseArgs } from 'node:util';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { choose, destination, host } from '../lib/targets.mjs';
import {
  home,
  hash,
  readState,
  save,
  locked,
  prepareContent,
  installLink,
  status,
  drop
} from '../lib/store.mjs';

const pkg = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const catalog = JSON.parse(fs.readFileSync(path.join(pkg, 'catalog.json')));
const help = `打工药丸 Skills
安装或升级到最新版，再跑同一条命令就行。
  npx -y @workpill/skills@latest add workpill-ppt [--agent claude-code,pi] [--project]
  npx -y @workpill/skills list
  npx -y @workpill/skills doctor [workpill-ppt]
  npx -y @workpill/skills remove workpill-ppt [--agent pi] [--project]
默认使用个人目录；--project 使用当前目录。--json 输出机器可读结果。
目标：codex、claude-code、pi、grok、antigravity、workbuddy（桌面）、codebuddy（Code CLI）。`;
const prompts = { pi: '/skill:', 'claude-code': '/', codex: '$' };
function result(row, extra = {}) {
  return {
    skill: row.skill,
    agents: row.agents,
    version: row.version,
    scope: row.project || '个人',
    path: row.path,
    status: status(row),
    next:
      row.method === 'import'
        ? 'WorkBuddy → 技能 → 添加技能 → 上传技能，选择此 ZIP'
        : row.agents
            .map(
              (a) =>
                a +
                '：' +
                (prompts[a]
                  ? prompts[a] + row.skill
                  : '请使用 ' + row.skill + ' 制作演示文稿')
            )
            .join('；'),
    ...extra
  };
}
function importZip(dest, src, old) {
  const digest = hash(src);
  const current = fs.lstatSync(dest, { throwIfNoEntry: false });
  if (current) {
    if (!current.isFile()) throw Error('保留已有路径：' + dest);
    const actual = hash(dest);
    if (actual === digest) return digest;
    if (!old || actual !== old.digest) throw Error('保留已有导入包：' + dest);
  }
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  const tmp = dest + '.' + randomUUID();
  try {
    fs.copyFileSync(src, tmp);
    fs.renameSync(tmp, dest);
  } finally {
    fs.rmSync(tmp, { force: true });
  }
  return digest;
}
async function main() {
  const {
    positionals: [command, name, ...rest],
    values
  } = parseArgs({
    allowPositionals: true,
    options: {
      agent: { type: 'string' },
      project: { type: 'boolean' },
      json: { type: 'boolean' },
      help: { type: 'boolean', short: 'h' },
      version: { type: 'boolean', short: 'v' }
    }
  });
  if (values.version) {
    console.log(
      JSON.parse(fs.readFileSync(path.join(pkg, 'package.json'))).version
    );
    return;
  }
  if (values.help || !command || command === 'help') {
    console.log(help);
    return;
  }
  if (
    !['list', 'doctor', 'add', 'update', 'remove'].includes(command) ||
    rest.length ||
    (name && !Object.hasOwn(catalog, name))
  )
    throw Error(help);
  const project = values.project ? fs.realpathSync(process.cwd()) : null;
  const report = [];
  function show() {
    if (values.json) console.log(JSON.stringify(report, null, 2));
    else if (!report.length) console.log('没有相应的托管安装记录。');
    else
      for (const r of report)
        console.log(
          [r.agents.join(', '), r.status, r.version, r.path, r.next]
            .filter(Boolean)
            .join(' · ')
        );
  }
  if (['list', 'doctor'].includes(command)) {
    const targets = values.agent?.split(',');
    if (
      targets?.some(
        (id) => !Object.values(catalog).some((d) => d.targets.includes(id))
      )
    )
      throw Error('未知 Agent');
    for (const row of readState().filter(
      (r) =>
        (!name || r.skill === name) &&
        (!project || project === r.project) &&
        (!targets || targets.some((id) => r.agents.includes(id)))
    )) {
      const r = result(row);
      report.push(r);
      if (command === 'doctor') {
        if (row.method === 'import') {
          if (r.status !== '待客户端导入') process.exitCode = 2;
          continue;
        }
        if (r.status !== '入口已安装') {
          process.exitCode = 2;
          continue;
        }
        const check = spawnSync(
          process.execPath,
          [path.join(row.path, catalog[row.skill].doctor), 'doctor'],
          { encoding: 'utf8' }
        );
        r.runtime = (
          check.stdout ||
          check.stderr ||
          check.error?.message ||
          ''
        ).trim();
        r.next += '\n' + r.runtime;
        if (check.status !== 0) process.exitCode = 2;
      }
    }
    if (command === 'doctor' && !report.length) process.exitCode = 2;
    show();
    return;
  }
  if (!name) throw Error(help);
  const def = catalog[name];
  const tracked = readState().filter(
    (r) => r.skill === name && r.project === project
  );
  // A plain terminal has no host marker. Reuse this scope's previous selection.
  const reuse = command === 'add' && !values.agent && !host() && tracked.length > 0;
  const updateOnly = command === 'update' || reuse;
  const registered = [...new Set(tracked.flatMap((r) => r.agents))].join(',');
  if (updateOnly && !values.agent && !registered) {
    show();
    return;
  }
  const ids = await choose(
    values.agent || (updateOnly ? registered : undefined),
    def.targets,
    name,
    command
  );
  const pending = new Map();
  for (const id of ids) {
    const dest =
      destination(id, project, name) ||
      path.join(home, 'imports', name + '.zip');
    pending.set(dest, [...(pending.get(dest) || []), id]);
  }
  await locked(async () => {
    const rows = readState();
    for (const [dest, selected] of pending) {
      const i = rows.findIndex((r) => r.path === dest && r.skill === name);
      const old = i >= 0 ? rows[i] : null;
      try {
        if (command === 'remove') {
          if (!old || !selected.some((s) => old.agents.includes(s))) {
            report.push({
              agents: selected,
              status: '没有相应的托管安装记录',
              path: dest
            });
            continue;
          }
          const left = old.agents.filter((a) => !selected.includes(a));
          if (left.length) {
            old.agents = left;
            report.push(
              result(old, { status: '已取消所选目标登记，共享目录仍可见' })
            );
          } else {
            drop(old);
            rows.splice(i, 1);
            report.push({
              agents: selected,
              status:
                old.method === 'import'
                  ? '已移除本地导入包；已导入的技能可在 WorkBuddy 中卸载'
                  : '已移除入口',
              path: dest
            });
          }
        } else {
          if (updateOnly && !old) {
            report.push({
              agents: selected,
              status: '没有相应的托管安装记录',
              path: dest
            });
            continue;
          }
          const agents = [...new Set([...(old?.agents || []), ...selected])];
          const row = {
            skill: name,
            version: def.version,
            project,
            path: dest,
            agents
          };
          if (selected[0] === 'workbuddy' && !project) {
            row.method = 'import';
            row.digest = importZip(
              dest,
              path.join(pkg, 'imports', name + '.zip'),
              old
            );
          } else {
            row.method = 'link';
            row.content = prepareContent(pkg, name);
            installLink(dest, row.content, old);
          }
          if (i >= 0) rows[i] = row;
          else rows.push(row);
          report.push(result(row));
        }
        save(rows);
      } catch (e) {
        report.push({ agents: selected, status: e.message, path: dest });
        process.exitCode = 1;
      }
    }
  });
  show();
}
main().catch((e) => {
  console.error(e.message);
  process.exitCode = 1;
});
