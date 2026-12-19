import type { TipoCombustivel, VeiculoCriar, VeiculoResposta } from '../api/tipos';
import { LIMITES } from '../dados/limites';

export const COMBUSTIVEIS: { valor: TipoCombustivel; rotulo: string }[] = [
  { valor: 'FLEX', rotulo: 'Flex' },
  { valor: 'GASOLINA', rotulo: 'Gasolina' },
  { valor: 'ETANOL', rotulo: 'Etanol' },
  { valor: 'DIESEL', rotulo: 'Diesel' },
  { valor: 'ELETRICO', rotulo: 'Elétrico' },
  { valor: 'HIBRIDO', rotulo: 'Híbrido' },
];

export type FormVeiculo = {
  marca: string;
  modelo: string;
  motor: string;
  combustivel: TipoCombustivel | null;
  cilindrada: string;
  turbo: boolean;
  placa: string;
  ano_fabricacao: string;
  ano_modelo: string;
  km_atual: string;
};

export type Leitura<T> = { dados: T; erro?: undefined } | { erro: string; dados?: undefined };

export function formDeVeiculo(veiculo?: VeiculoResposta): FormVeiculo {
  return {
    marca: veiculo?.marca ?? '',
    modelo: veiculo?.modelo ?? '',
    motor: veiculo?.motor ?? '',
    combustivel: veiculo?.combustivel ?? null,
    cilindrada: veiculo?.cilindrada ?? '',
    turbo: veiculo?.turbo ?? false,
    placa: '',
    ano_fabricacao: veiculo ? String(veiculo.ano_fabricacao) : '',
    ano_modelo: veiculo ? String(veiculo.ano_modelo) : '',
    km_atual: veiculo ? String(veiculo.km_atual) : '',
  };
}

export function lerVeiculo(form: FormVeiculo): Leitura<VeiculoCriar> {
  const marca = form.marca.trim();
  const modelo = form.modelo.trim();
  const motor = form.motor.trim();
  if (marca.length < 2 || marca.length > LIMITES.marca) {
    return { erro: `Informe a marca (de 2 a ${LIMITES.marca} caracteres).` };
  }
  if (modelo.length < 2 || modelo.length > LIMITES.modelo) {
    return { erro: `Informe o modelo (de 2 a ${LIMITES.modelo} caracteres).` };
  }
  if (motor.length > LIMITES.motor) {
    return { erro: `O motor tem no máximo ${LIMITES.motor} caracteres.` };
  }
  if (form.combustivel === null) {
    return { erro: 'Escolha o combustível.' };
  }
  const cilindrada = form.cilindrada.trim().replace(',', '.');
  if (cilindrada !== '' && (!/^[0-9]{1,2}(\.[0-9])?$/.test(cilindrada) || Number(cilindrada) <= 0)) {
    return { erro: 'Cilindrada inválida. Use, por exemplo, 1.6.' };
  }
  if (cilindrada !== '' && form.combustivel === 'ELETRICO') {
    return { erro: 'Veículo elétrico não tem cilindrada.' };
  }
  const fabricacao = form.ano_fabricacao.trim();
  const anoModelo = form.ano_modelo.trim();
  if (!/^[0-9]{4}$/.test(fabricacao)) {
    return { erro: 'Informe o ano de fabricação com 4 dígitos.' };
  }
  if (!/^[0-9]{4}$/.test(anoModelo)) {
    return { erro: 'Informe o ano do modelo com 4 dígitos.' };
  }
  for (const ano of [Number(fabricacao), Number(anoModelo)]) {
    if (ano < LIMITES.anoMinimo || ano > LIMITES.anoMaximo) {
      return { erro: `O ano precisa estar entre ${LIMITES.anoMinimo} e ${LIMITES.anoMaximo}.` };
    }
  }
  const diferenca = Number(anoModelo) - Number(fabricacao);
  if (diferenca !== 0 && diferenca !== 1) {
    return { erro: 'O ano do modelo deve ser igual ao de fabricação ou no máximo 1 ano maior.' };
  }
  const km = form.km_atual.trim();
  if (km !== '' && (!/^[0-9]{1,7}$/.test(km) || Number(km) > LIMITES.kmMaximo)) {
    return { erro: `Quilometragem inválida. Use só números, até ${LIMITES.kmMaximo.toLocaleString('pt-BR')}.` };
  }
  const placa = form.placa.trim();
  if (placa.length > LIMITES.placa) {
    return { erro: `A placa tem no máximo ${LIMITES.placa} caracteres.` };
  }
  const dados: VeiculoCriar = {
    marca,
    modelo,
    motor: motor || null,
    combustivel: form.combustivel,
    cilindrada: cilindrada || null,
    turbo: form.turbo,
    ano_fabricacao: Number(fabricacao),
    ano_modelo: Number(anoModelo),
  };
  if (km !== '') {
    dados.km_atual = Number(km);
  }
  if (placa !== '') {
    dados.placa = placa;
  }
  return { dados };
}
