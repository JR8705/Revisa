import { SessaoPerdida } from '../api/erros';
import type { UsuarioResposta } from '../api/tipos';
import type { ClienteApi } from './cliente';
import { mensagemDeErro } from './mensagem';

export type Restauracao =
  | { situacao: 'dentro'; usuario: UsuarioResposta }
  | { situacao: 'fora' }
  | { situacao: 'erro'; aviso: string };

export async function restaurarSessao(
  cliente: Pick<ClienteApi, 'temSessaoGuardada' | 'pedir'>,
): Promise<Restauracao> {
  try {
    if (!(await cliente.temSessaoGuardada())) {
      return { situacao: 'fora' };
    }
    const usuario = await cliente.pedir<UsuarioResposta>('GET', '/usuarios/me');
    return { situacao: 'dentro', usuario };
  } catch (erro) {
    if (erro instanceof SessaoPerdida) {
      return { situacao: 'fora' };
    }
    return { situacao: 'erro', aviso: mensagemDeErro(erro) };
  }
}
