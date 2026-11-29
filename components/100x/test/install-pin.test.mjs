import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { listFiles, PLUGIN_DIR } from '../lib/claude-plugin.mjs';
import { PINS } from '../lib/pins.mjs';
import { ROOT } from './helpers.mjs';

const read = (rel) => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const version = '0.1.1'; // The preserved original upstream release, not this adapted package.
const FILE = `100x-engineer-skill-${version}.tgz`;
const URL = `https://github.com/DeadInternetStudios/100x-engineer-skill/releases/download/v${version}/${FILE}`;
const PLUGIN_README = `${PLUGIN_DIR}/README.md`;
const INSTALL_PAGE = 'docs/install.md';
const SHA256 = /\b[0-9a-f]{64}\b/g;
const checksums = (rel) => [...new Set(read(rel).match(SHA256) ?? [])];

test('the plugin installs the integrated checkout without running package scripts', () => {
  const readme = read(PLUGIN_README);
  const lines = readme.split('\n');
  const install = lines.findIndex((line) => line.includes('npm install -g --ignore-scripts ./components/100x &&'));
  const setup = lines.findIndex((line) => line.trim() === '100x install');
  assert.ok(install >= 0 && setup > install, 'install the local package without scripts before setup');
  assert.ok(readme.includes('trusted Agentic Workbench checkout'));
  assert.ok(!readme.includes(URL), 'do not silently install the upstream edition');
});

test('the original upstream release reference retains its SHA-256 and is identified separately', () => {
  const page = checksums(INSTALL_PAGE);
  assert.equal(page.length, 1, 'the original release has one checksum');
  assert.equal(read(INSTALL_PAGE).split(page[0]).length - 1, 3, 'list the digest and verify both shell and PowerShell downloads');
  assert.ok(read(INSTALL_PAGE).includes('not the integrated Workbench'));
});

// The root README is inside the release file, so it cannot carry that file's checksum. A copy of the commands without it would run without the check, which a reader
// who pastes the whole block cannot tell apart from the real thing. So the README holds no command that fetches or installs the tool, and links to the one that does.
test('the root README directs integrated installations to the Workbench checkout', () => {
  const readme = read('README.md');
  assert.deepEqual(readme.match(SHA256) ?? [], [], 'no 64-hex string in the packed README');
  assert.doesNotMatch(readme, /\bcurl\b|npm (install|i|add) -g|releases\/download/, 'no download or global install in the README');
  assert.ok(readme.includes('docs/install.md#from-a-workbench-checkout'));
  assert.match(read(INSTALL_PAGE), /^### From a Workbench checkout$/m);
});

test('the install page does not go on to install when the checksum or npm fails', () => {
  const page = read(INSTALL_PAGE);
  const bash = page.split('\n').filter((line) => line.includes(FILE) || line.startsWith('100x install'));
  const chain = bash.slice(0, 4);
  assert.deepEqual(chain.map((line) => line.trimEnd().endsWith('&&') || line === '100x install'), [true, true, true, true], 'every shell line stops the chain when it fails');
  const powershell = page.split('\n').find((line) => line.startsWith('if ((Get-FileHash'));
  assert.ok(powershell?.includes('if ($LASTEXITCODE -eq 0) { 100x install }'), 'PowerShell runs 100x install only after npm exits 0');
  assert.ok(page.includes('`--ignore-scripts`'), 'the page says the pinned installs run no package script');
});

test('no step in the plugin folder or the install docs installs code from a branch, a bare name or a latest tag', () => {
  const under = (dir) => listFiles(path.join(ROOT, dir)).map((rel) => `${dir}/${rel}`);
  const files = [...under(PLUGIN_DIR), ...under('skills'), 'README.md', INSTALL_PAGE];
  for (const rel of files.filter((file) => file.endsWith('.md'))) {
    const text = read(rel);
    assert.doesNotMatch(text, /npm (install|i|add) [^\n]*github:/, `${rel} installs from a branch`);
    assert.doesNotMatch(text, /@latest\b/, `${rel} installs a latest tag`);
    assert.doesNotMatch(text, /\|\s*(ba)?sh\b/, `${rel} pipes a download into a shell`);
    if (rel.startsWith(PLUGIN_DIR)) assert.doesNotMatch(text, /\bnpx\s/, `${rel} runs a package that is not pinned`);
  }
});

test('the docs name the same versions of Playwright and the Cursor SDK that the tool pins', () => {
  for (const rel of [PLUGIN_README, INSTALL_PAGE]) {
    const text = read(rel);
    assert.ok(text.includes(`Playwright ${PINS.playwright.version}`), `${rel} names Playwright ${PINS.playwright.version}`);
    assert.ok(text.includes(`@cursor/sdk\` ${PINS['@cursor/sdk'].version}`), `${rel} names @cursor/sdk ${PINS['@cursor/sdk'].version}`);
  }
});
