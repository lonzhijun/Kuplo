// Share the model credential saved by More → model settings with console assistants.
import {readFileSync} from 'node:fs';
import {parseCredentialsDocument} from '../runtime/node_modules/@deepseek-ai/dsh-credentials-local/lib/index.js';
try {
  const file=process.argv[2];
  process.stdout.write(parseCredentialsDocument(readFileSync(file,'utf8'),file).refs.get('DEEPSEEK_API_KEY') || '');
} catch {
  process.stderr.write('无法读取模型凭证配置');
  process.exitCode=1;
}
