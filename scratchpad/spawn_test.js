const { spawnSync } = require('child_process');
const fs = require('fs');
console.log('start');
// 1. output to a file handle, no pipes
const out = fs.openSync('child_out.txt', 'w');
let r = spawnSync('python', ['-c', 'import sys; print("hello from python", sys.version.split()[0])'], { stdio: ['ignore', out, out], timeout: 20000 });
fs.closeSync(out);
console.log('file-handles: status', r.status, 'error', r.error && r.error.code, '| text:', fs.readFileSync('child_out.txt', 'utf8').trim());
// 2. inherit
r = spawnSync('python', ['-c', 'print(1)'], { stdio: 'inherit', timeout: 20000 });
console.log('inherit: status', r.status, 'error', r.error && r.error.code);
// 3. pipes, with a timeout so it cannot hang forever
r = spawnSync('python', ['-c', 'print(2)'], { encoding: 'utf8', timeout: 15000 });
console.log('pipes: status', r.status, 'error', r.error && r.error.code, 'stdout', JSON.stringify(r.stdout));
const out4 = require('child_process').execFileSync('python', ['-c', 'print("execFileSync ok")'], { encoding: 'utf8' });
console.log('execFileSync returned:', JSON.stringify(out4));
console.log('execSync returned:', JSON.stringify(require('child_process').execSync('echo shell ok', { encoding: 'utf8' })));
try { require('child_process').execFileSync('python', ['-c', 'import sys; print("bad"); sys.exit(3)']); } catch (e) { console.log('failure surfaced: status', e.status, 'stdout', String(e.stdout).trim()); }
