const { existsSync } = require('node:fs');
const { resolve, join } = require('node:path');
const { spawn } = require('node:child_process');

const root = resolve(__dirname, '..');
const venv = join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const python = process.env.VARIANTS_PYTHON || (existsSync(venv) ? venv : 'python');
const args = process.argv.slice(2);
const testing = args[0] === '--test';
const child = spawn(python, testing ? ['-m', 'unittest', 'discover', '-s', 'tests', '-v'] : ['-u', '-m', 'variants_research.portal', ...args], {
  cwd: root,
  stdio: 'inherit',
  shell: false,
  env: { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' },
});
// Python recibe Ctrl+C en el mismo grupo de consola y guarda la salida por sí mismo.
process.on('SIGINT', () => {});
child.on('error', error => {
  console.error(`No se pudo iniciar Python: ${error.message}\nCree .venv e instale requirements.txt (consulte README.md).`);
  process.exitCode = 1;
});
child.on('exit', (code, signal) => { process.exitCode = code ?? (signal ? 130 : 1); });
