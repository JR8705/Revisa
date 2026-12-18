import {
  ErroApi,
  ErroLimite,
  ErroRede,
  SessaoPerdida,
  mensagemDoCorpo,
  segundosDeEspera,
} from '../api/erros';
import type { TokenResposta, UsuarioCriar, UsuarioResposta } from '../api/tipos';
import type { Cofre } from './cofre';

type Metodo = 'GET' | 'POST' | 'PATCH' | 'DELETE';
type Buscar = (url: string, opcoes: RequestInit) => Promise<Response>;

const MARGEM_MS = 30_000;

export class ClienteApi {
  private acesso: string | null = null;
  private venceEm = 0;
  private renovando: Promise<void> | null = null;
  private bloqueadoAte = 0;
  aoPerderSessao: () => void = () => {};

  constructor(
    private readonly base: string,
    private readonly cofre: Cofre,
    private readonly buscar: Buscar = (url, opcoes) => fetch(url, opcoes),
    private readonly agora: () => number = Date.now,
  ) {}

  async temSessaoGuardada(): Promise<boolean> {
    return (await this.cofre.ler()) !== null;
  }

  async entrar(email: string, senha: string): Promise<void> {
    const resposta = await this.enviar('POST', '/login', { email, senha });
    await this.receberTokens(resposta, 'E-mail ou senha inválidos.');
  }

  async cadastrar(dados: UsuarioCriar): Promise<void> {
    const resposta = await this.enviar('POST', '/usuarios', dados);
    await this.lerCorpo<UsuarioResposta>(resposta, 'Não foi possível criar a conta.');
    await this.entrar(dados.email, dados.senha);
  }

  async pedir<T>(metodo: Metodo, caminho: string, corpo?: unknown): Promise<T> {
    if (this.renovando) {
      await this.renovando;
    }
    if (this.acesso === null || this.agora() >= this.venceEm) {
      await this.renovar();
    }
    const usado = this.acesso;
    let resposta = await this.enviar(metodo, caminho, corpo, usado);
    if (resposta.status === 401) {
      if (this.acesso === usado) {
        await this.renovar();
      } else if (this.renovando) {
        await this.renovando;
      }
      resposta = await this.enviar(metodo, caminho, corpo, this.acesso);
      if (resposta.status === 401) {
        await this.perderSessao();
        throw new SessaoPerdida();
      }
    }
    return this.lerCorpo<T>(resposta, 'Não foi possível concluir o pedido.');
  }

  renovar(): Promise<void> {
    const espera = this.bloqueadoAte - this.agora();
    if (!this.renovando && espera > 0) {
      return Promise.reject(new ErroLimite(Math.ceil(espera / 1000)));
    }
    if (!this.renovando) {
      this.renovando = this.executarRenovacao().finally(() => {
        this.renovando = null;
      });
    }
    return this.renovando;
  }

  async sair(): Promise<void> {
    if (this.renovando) {
      await this.renovando.catch(() => {});
    }
    let resposta = this.acesso ? await this.enviar('POST', '/logout', undefined, this.acesso) : null;
    if (resposta === null || resposta.status === 401) {
      try {
        await this.renovar();
      } catch (erro) {
        if (erro instanceof SessaoPerdida) {
          return;
        }
        throw erro;
      }
      resposta = await this.enviar('POST', '/logout', undefined, this.acesso);
    }
    if (resposta.status === 401) {
      await this.perderSessao();
      return;
    }
    if (resposta.status !== 204) {
      throw new ErroApi(resposta.status, 'Não foi possível sair agora. Tente de novo.');
    }
    await this.limpar();
  }

  private async executarRenovacao(): Promise<void> {
    const token = await this.cofre.ler();
    if (token === null) {
      await this.perderSessao();
      throw new SessaoPerdida();
    }
    let resposta: Response;
    try {
      resposta = await this.enviar('POST', '/login/renovar', { refresh_token: token });
    } catch {
      await this.perderSessao();
      throw new SessaoPerdida();
    }
    if (resposta.status === 429) {
      const segundos = segundosDeEspera(resposta.headers.get('Retry-After'));
      this.bloqueadoAte = this.agora() + segundos * 1000;
      throw new ErroLimite(segundos);
    }
    if (!resposta.ok) {
      await this.perderSessao();
      throw new SessaoPerdida();
    }
    try {
      await this.receberTokens(resposta, 'A sessão terminou.');
    } catch {
      await this.perderSessao();
      throw new SessaoPerdida();
    }
  }

  private async receberTokens(resposta: Response, padrao: string): Promise<void> {
    const tokens = await this.lerCorpo<TokenResposta>(resposta, padrao);
    await this.cofre.guardar(tokens.refresh_token);
    this.acesso = tokens.access_token;
    this.venceEm = this.agora() + tokens.expires_in * 1000 - MARGEM_MS;
  }

  private async enviar(
    metodo: Metodo,
    caminho: string,
    corpo?: unknown,
    token?: string | null,
  ): Promise<Response> {
    const cabecalhos: Record<string, string> = {};
    if (corpo !== undefined) {
      cabecalhos['Content-Type'] = 'application/json';
    }
    if (token) {
      cabecalhos.Authorization = `Bearer ${token}`;
    }
    try {
      return await this.buscar(this.base + caminho, {
        method: metodo,
        headers: cabecalhos,
        body: corpo === undefined ? undefined : JSON.stringify(corpo),
      });
    } catch {
      throw new ErroRede();
    }
  }

  private async lerCorpo<T>(resposta: Response, padrao: string): Promise<T> {
    if (resposta.status === 429) {
      throw new ErroLimite(segundosDeEspera(resposta.headers.get('Retry-After')));
    }
    if (resposta.status === 204) {
      return undefined as T;
    }
    let corpo: unknown = null;
    try {
      corpo = await resposta.json();
    } catch {
      corpo = null;
    }
    if (!resposta.ok) {
      throw new ErroApi(resposta.status, mensagemDoCorpo(corpo, padrao));
    }
    return corpo as T;
  }

  private async limpar(): Promise<void> {
    this.acesso = null;
    this.venceEm = 0;
    await this.cofre.apagar();
  }

  private async perderSessao(): Promise<void> {
    await this.limpar();
    this.aoPerderSessao();
  }
}
