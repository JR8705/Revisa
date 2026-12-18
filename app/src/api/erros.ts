export class ErroApi extends Error {
  constructor(
    public readonly status: number,
    mensagem: string,
  ) {
    super(mensagem);
    this.name = 'ErroApi';
  }
}

export class ErroLimite extends ErroApi {
  constructor(public readonly segundos: number) {
    super(429, `Muitas tentativas. Tente de novo em ${segundos} s.`);
    this.name = 'ErroLimite';
  }
}

export class ErroRede extends Error {
  constructor() {
    super('Sem resposta do servidor. Confira a conexão e tente de novo.');
    this.name = 'ErroRede';
  }
}

export class SessaoPerdida extends Error {
  constructor() {
    super('A sessão terminou. Entre de novo com a senha.');
    this.name = 'SessaoPerdida';
  }
}

export function segundosDeEspera(valor: string | null): number {
  const segundos = Number(valor);
  return Number.isFinite(segundos) && segundos > 0 ? Math.ceil(segundos) : 60;
}

export function mensagemDoCorpo(corpo: unknown, padrao: string): string {
  if (corpo && typeof corpo === 'object' && 'detail' in corpo) {
    const detalhe = (corpo as { detail: unknown }).detail;
    if (typeof detalhe === 'string') {
      return detalhe;
    }
    if (Array.isArray(detalhe)) {
      const mensagens = detalhe
        .map((item) => (item && typeof item.msg === 'string' ? item.msg : null))
        .filter((msg): msg is string => msg !== null);
      if (mensagens.length > 0) {
        return mensagens.join('\n');
      }
    }
  }
  return padrao;
}
