import { ErroApi, ErroRede, SessaoPerdida } from '../api/erros';

export function mensagemDeErro(erro: unknown): string {
  if (erro instanceof ErroApi || erro instanceof ErroRede || erro instanceof SessaoPerdida) {
    return erro.message;
  }
  return 'Algo deu errado. Tente de novo.';
}
