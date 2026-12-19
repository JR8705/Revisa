export type UsuarioCriar = {
  nome: string;
  email: string;
  senha: string;
};

export type LoginEntrada = {
  email: string;
  senha: string;
};

export type RenovacaoEntrada = {
  refresh_token: string;
};

export type TokenResposta = {
  access_token: string;
  refresh_token: string;
  token_type?: string;
  expires_in: number;
};

export type UsuarioResposta = {
  id: number;
  nome: string;
  email: string;
};

export type TipoCombustivel = 'FLEX' | 'GASOLINA' | 'ETANOL' | 'DIESEL' | 'ELETRICO' | 'HIBRIDO';

export type VeiculoCriar = {
  marca: string;
  modelo: string;
  motor?: string | null;
  combustivel: TipoCombustivel;
  cilindrada?: number | string | null;
  turbo?: boolean;
  placa?: string | null;
  ano_fabricacao: number;
  ano_modelo: number;
  km_atual?: number;
};

export type VeiculoAtualizar = {
  marca?: string;
  modelo?: string;
  motor?: string | null;
  combustivel?: TipoCombustivel;
  cilindrada?: number | string | null;
  turbo?: boolean;
  placa?: string | null;
  ano_fabricacao?: number;
  ano_modelo?: number;
  km_atual?: number;
};

export type VeiculoResposta = {
  id: number;
  marca: string;
  modelo: string;
  motor: string | null;
  combustivel: TipoCombustivel;
  cilindrada: string | null;
  turbo: boolean;
  ano_fabricacao: number;
  ano_modelo: number;
  km_atual: number;
};

export type OficinaCriar = {
  nome: string;
  cidade?: string | null;
  telefone?: string | null;
};

export type OficinaResposta = {
  id: number;
  nome: string;
  cidade: string | null;
  telefone: string | null;
};
