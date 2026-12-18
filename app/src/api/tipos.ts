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
  token_type: string;
  expires_in: number;
};

export type UsuarioResposta = {
  id: number;
  nome: string;
  email: string;
};
