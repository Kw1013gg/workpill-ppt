import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { createInterface } from 'node:readline/promises';
import { detectAgents, getSupportedAgents } from 'skills';

const adapters = new Map(getSupportedAgents().map((item) => [item.id, item]));
export function host(env = process.env) {
  if (env.WORKPILL_AGENT) return env.WORKPILL_AGENT;
  const markers = {
    codex: env.CODEX_THREAD_ID || env.CODEX_SESSION_ID,
    'claude-code': env.CLAUDECODE || env.CLAUDE_CODE_SESSION_ID,
    pi: env.PI_CODING_AGENT
  };
  const active = Object.keys(markers).filter((key) => markers[key]);
  return active.length === 1 ? active[0] : undefined;
}
export function destination(id, project, name) {
  if (id === 'workbuddy' && !project) return null;
  const target = adapters.get(id === 'workbuddy' ? 'codebuddy' : id);
  if (!target) throw Error('未注册目标 ' + id);
  const shared = id === 'grok';
  const dir = project
    ? path.resolve(project, shared ? '.agents/skills' : target.projectSkillsDir)
    : shared
      ? path.join(os.homedir(), '.agents/skills')
      : target.globalSkillsDir;
  return path.join(dir, name);
}
export async function choose(explicit, ids, skill, command) {
  const current = host();
  const raw = explicit || current;
  if (raw) {
    const result = [...new Set(raw.split(',').map((s) => s.trim()))];
    if (result.some((id) => !ids.includes(id)))
      throw Error('可选 Agent：' + ids.join(', '));
    return result;
  }
  if (!process.stdin.isTTY || !process.stdout.isTTY) {
    throw Error(
      '未识别当前宿主。可选 ' +
        ids.join(', ') +
        '。请按实际宿主重试，例如 npx -y @workpill/skills@latest ' +
        command +
        ' ' +
        skill +
        ' --agent pi'
    );
  }
  const { agents } = await detectAgents({ cwd: process.cwd() });
  const detected = new Set(agents.map((a) => a.id));
  if (
    process.platform === 'darwin' &&
    fs.existsSync('/Applications/WorkBuddy.app')
  )
    detected.add('workbuddy');
  const order = [...ids].sort(
    (a, b) => Number(detected.has(b)) - Number(detected.has(a))
  );
  console.log(
    order
      .map(
        (id, i) => i + 1 + '. ' + id + (detected.has(id) ? '（已检测到）' : '')
      )
      .join('\n')
  );
  const rl = createInterface({ input: process.stdin, output: process.stdout });
  try {
    const answer = (
      await rl.question('选择 Agent，可输入多个编号或名称，用逗号分隔：')
    ).trim();
    if (!answer) throw Error('未选择目标');
    return choose(
      answer
        .split(/[,，\s]+/)
        .map((s) => (/^\d+$/.test(s) ? order[Number(s) - 1] || '?' : s))
        .join(','),
      ids,
      skill,
      command
    );
  } finally {
    rl.close();
  }
}
