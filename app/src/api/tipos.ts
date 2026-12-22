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

export type StatusOrcamento = 'PENDENTE' | 'APROVADO' | 'RECUSADO';

export type TipoItem = 'PECA' | 'MAO_OBRA';

export type TipoAlerta =
  | 'TROCA_RECENTE'
  | 'PRECO_ACIMA_MEDIA'
  | 'MAO_OBRA_ALTA'
  | 'ITEM_DUPLICADO'
  | 'ITEM_GENERICO'
  | 'CONSUMIVEL_CARO'
  | 'VALOR_ZERADO';

export type Severidade = 'ALTA' | 'MEDIA' | 'BAIXA';

export type GrupoItem =
  | 'FLUIDOS'
  | 'FILTROS'
  | 'FREIOS'
  | 'MOTOR'
  | 'INJECAO'
  | 'SUSPENSAO'
  | 'ELETRICA'
  | 'TRANSMISSAO'
  | 'SERVICOS';

export type CategoriaResposta = {
  id: number;
  nome: string;
  grupo: GrupoItem;
  intervalo_km: number | null;
  intervalo_meses: number | null;
};

export type OrcamentoCriar = {
  id_oficina: number;
  data_emissao: string;
  km: number;
};

export type OrcamentoAtualizar = {
  id_oficina?: number;
  data_emissao?: string;
  km?: number;
  status?: StatusOrcamento;
};

export type OrcamentoResposta = {
  id: number;
  id_veiculo: number;
  id_oficina: number;
  data_emissao: string;
  km: number;
  status: StatusOrcamento;
};

export type OrcamentoResumoResposta = {
  id: number;
  id_veiculo: number;
  id_oficina: number;
  data_emissao: string;
  km: number;
  status: StatusOrcamento;
  total: string;
};

export type OrcamentoDetalheResposta = {
  id: number;
  id_veiculo: number;
  id_oficina: number;
  data_emissao: string;
  km: number;
  status: StatusOrcamento;
  itens: ItemOrcamentoResposta[];
  total: string;
};

export type ItemOrcamentoCriar = {
  id_categoria: number;
  descricao: string;
  tipo: TipoItem;
  quantidade: number | string;
  valor_unitario: number | string;
};

export type ItemOrcamentoAtualizar = {
  id_categoria?: number;
  descricao?: string;
  tipo?: TipoItem;
  quantidade?: number | string;
  valor_unitario?: number | string;
};

export type ItemOrcamentoResposta = {
  id: number;
  id_categoria: number;
  descricao: string;
  tipo: TipoItem;
  quantidade: string;
  valor_unitario: string;
  subtotal: string;
};

export type AlertaResposta = {
  tipo: TipoAlerta;
  severidade: Severidade;
  id_item: number | null;
  mensagem: string;
};

export type ReferenciaComunidade = {
  mediana: string;
  usuarios: number;
  diferenca_percentual: string;
};

export type ReferenciaMercado = {
  valor_min: string;
  valor_max: string;
};

export type ComparacaoItemResposta = {
  id: number;
  id_categoria: number;
  descricao: string;
  tipo: TipoItem;
  quantidade: string;
  valor_unitario: string;
  subtotal: string;
  comunidade: ReferenciaComunidade | null;
  mercado: ReferenciaMercado | null;
};
