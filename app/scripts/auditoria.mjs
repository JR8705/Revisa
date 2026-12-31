import { execFileSync } from 'node:child_process';

const ACEITOS = new Set([
  'GHSA-g3hv-75wg-m249',
  'GHSA-c859-jr93-m5j4',
  'GHSA-3g3m-2fjr-6pw4',
  'GHSA-qxr8-q827-836c',
  'GHSA-c6wh-w8c3-cv3g',
  'GHSA-ph72-6qx5-m2gq',
]);

if (!process.env.npm_execpath) {
  console.error('Rode com npm run auditoria.');
  process.exit(2);
}
let saida;
try {
  saida = execFileSync(process.execPath, [process.env.npm_execpath, 'audit', '--json'], {
    encoding: 'utf8',
  });
} catch (erro) {
  saida = erro.stdout;
}
const relatorio = JSON.parse(saida);
const novos = new Set();
for (const vulneravel of Object.values(relatorio.vulnerabilities ?? {})) {
  for (const via of vulneravel.via) {
    if (typeof via === 'object') {
      const id = via.url.split('/').pop();
      if (!ACEITOS.has(id)) {
        novos.add(`${via.name}: ${id} (${via.severity}) ${via.title}`);
      }
    }
  }
}
if (novos.size > 0) {
  console.error('Vulnerabilidades fora da lista de aceitas:');
  for (const linha of novos) {
    console.error(`- ${linha}`);
  }
  process.exit(1);
}
console.log(`npm audit: nenhuma vulnerabilidade nova (${ACEITOS.size} aceitas e documentadas).`);
