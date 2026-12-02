import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { createHash, randomUUID } from 'node:crypto';
import lockfile from 'proper-lockfile';

export const home = path.resolve(
  process.env.WORKPILL_HOME || path.join(os.homedir(), '.workpill')
);
const receipt = path.join(home, 'installs.json');
export const hash = (file) =>
  createHash('sha256').update(fs.readFileSync(file)).digest('hex');
function stat(f) {
  return fs.lstatSync(f, { throwIfNoEntry: false });
}
export function readState() {
  return fs.existsSync(receipt) ? JSON.parse(fs.readFileSync(receipt)) : [];
}
export function save(rows) {
  const tmp = receipt + '.' + randomUUID();
  try {
    fs.writeFileSync(tmp, JSON.stringify(rows, null, 2), { mode: 0o600 });
    fs.renameSync(tmp, receipt);
  } finally {
    fs.rmSync(tmp, { force: true });
  }
}
export async function locked(fn) {
  fs.mkdirSync(home, { recursive: true });
  const release = await lockfile.lock(home, {
    realpath: true,
    stale: 60000,
    retries: { retries: 20, minTimeout: 100, maxTimeout: 500 }
  });
  try {
    return await fn();
  } finally {
    await release();
  }
}
function inspectTree(dir, files, fonts, prefix = '') {
  for (const entry of fs.readdirSync(path.join(dir, prefix), {
    withFileTypes: true
  })) {
    const rel = prefix ? prefix + '/' + entry.name : entry.name;
    if (entry.isDirectory()) {
      inspectTree(dir, files, fonts, rel);
      continue;
    }
    const expected = files[rel] || fonts[rel];
    if (!entry.isFile() || !expected || hash(path.join(dir, rel)) !== expected)
      throw Error('保留本地改动：' + path.join(dir, rel));
  }
}
export function verify(dir, meta) {
  if (!stat(dir)?.isDirectory()) throw Error('技能内容目录不可用：' + dir);
  inspectTree(dir, meta.files, meta.fonts);
  for (const rel of Object.keys(meta.files))
    if (!stat(path.join(dir, rel))?.isFile())
      throw Error('技能文件缺失：' + rel);
}
function inventoryPath(content) {
  return content + '.json';
}
function trustedMeta(content) {
  const inventory = inventoryPath(content);
  if (hash(inventory) !== path.basename(content))
    throw Error('安装清单被修改，已保留 ' + content);
  return JSON.parse(fs.readFileSync(inventory));
}
export function prepareContent(pkg, name) {
  const file = path.join(pkg, 'imports', name + '.json');
  const meta = JSON.parse(fs.readFileSync(file));
  const dir = path.join(home, 'content', name, hash(file));
  const inventory = inventoryPath(dir);
  if (!stat(dir)) {
    fs.mkdirSync(path.dirname(dir), { recursive: true });
    const stage = fs.mkdtempSync(dir + '.tmp-');
    try {
      fs.cpSync(path.join(pkg, 'payload', name), stage, { recursive: true });
      verify(stage, meta);
      fs.renameSync(stage, dir);
    } finally {
      fs.rmSync(stage, { recursive: true, force: true });
    }
  } else verify(dir, meta);
  if (!stat(inventory))
    fs.copyFileSync(file, inventory, fs.constants.COPYFILE_EXCL);
  trustedMeta(dir);
  return dir;
}
function points(dest, content) {
  if (!content || !stat(dest)?.isSymbolicLink()) return false;
  const target = path.resolve(path.dirname(dest), fs.readlinkSync(dest));
  if (target === content) return true;
  try {
    return fs.realpathSync(dest) === fs.realpathSync(content);
  } catch {
    return false;
  }
}
export function status(row) {
  if (row.method === 'import')
    return stat(row.path)?.isFile() && hash(row.path) === row.digest
      ? '待客户端导入'
      : '导入包缺失或已修改';
  if (!stat(row.path)) return '入口缺失';
  return points(row.path, row.content) ? '入口已安装' : '入口已变动，保留';
}
export function installLink(dest, content, prior) {
  const existing = stat(dest);
  if (points(dest, content)) return;
  if (existing) {
    if (!prior || !points(dest, prior.content))
      throw Error('保留已有开发版或同名目录：' + dest);
    verify(prior.content, trustedMeta(prior.content));
  }
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  if (!existing) {
    fs.symlinkSync(
      content,
      dest,
      process.platform === 'win32' ? 'junction' : 'dir'
    );
    return;
  }
  const tmp = dest + '.new-' + randomUUID();
  fs.symlinkSync(
    content,
    tmp,
    process.platform === 'win32' ? 'junction' : 'dir'
  );
  try {
    if (process.platform !== 'win32') fs.renameSync(tmp, dest);
    else {
      // Windows cannot replace a junction with rename. Restore the original on failure.
      fs.unlinkSync(dest);
      try {
        fs.renameSync(tmp, dest);
      } catch (e) {
        fs.symlinkSync(prior.content, dest, 'junction');
        throw e;
      }
    }
  } finally {
    if (stat(tmp)) fs.unlinkSync(tmp);
  }
}
export function drop(row) {
  if (!stat(row.path)) return;
  if (row.method === 'import') {
    if (!stat(row.path).isFile() || hash(row.path) !== row.digest)
      throw Error('保留修改过的文件：' + row.path);
  } else {
    if (!points(row.path, row.content))
      throw Error('保留非托管入口：' + row.path);
    verify(row.content, trustedMeta(row.content));
  }
  fs.unlinkSync(row.path);
}
