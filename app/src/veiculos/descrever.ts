import type { VeiculoResposta } from '../api/tipos';
import { COMBUSTIVEIS } from './formulario';

export function tituloDoVeiculo(veiculo: VeiculoResposta): string {
  return `${veiculo.marca} ${veiculo.modelo}`;
}

export function detalheDoVeiculo(veiculo: VeiculoResposta): string {
  const combustivel = COMBUSTIVEIS.find((opcao) => opcao.valor === veiculo.combustivel)?.rotulo ?? veiculo.combustivel;
  const km = veiculo.km_atual.toLocaleString('pt-BR');
  return `${veiculo.ano_fabricacao}/${veiculo.ano_modelo} · ${combustivel} · ${km} km`;
}
