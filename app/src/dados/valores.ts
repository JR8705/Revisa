import { LIMITES } from './limites';

export function lerDecimal(texto: string): string | null {
  const limpo = texto.trim();
  let normal: string;
  if (/^[1-9][0-9]{0,2}(\.[0-9]{3})+(,[0-9]{1,2})?$/.test(limpo)) {
    normal = limpo.replace(/\./g, '').replace(',', '.');
  } else if (/^[0-9]+([.,][0-9]{1,2})?$/.test(limpo)) {
    normal = limpo.replace(',', '.');
  } else {
    return null;
  }
  normal = normal.replace(/^0+(?=[0-9])/, '');
  const inteiros = normal.split('.')[0].length;
  return inteiros <= LIMITES.digitosValor - LIMITES.casasValor ? normal : null;
}

export function formatarReais(valor: string): string {
  const [inteiro, centavos = ''] = valor.split('.');
  return `R$ ${inteiro.replace(/\B(?=([0-9]{3})+(?![0-9]))/g, '.')},${centavos.padEnd(2, '0')}`;
}

export function formatarQuantidade(valor: string): string {
  const curto = valor.includes('.') ? valor.replace(/\.?0+$/, '') : valor;
  return curto.replace('.', ',');
}

export function lerData(texto: string, hoje: Date = new Date()): string | null {
  const partes = /^([0-9]{2})\/?([0-9]{2})\/?([0-9]{4})$/.exec(texto.trim());
  if (!partes) {
    return null;
  }
  const [dia, mes, ano] = [Number(partes[1]), Number(partes[2]), Number(partes[3])];
  const data = new Date(ano, mes - 1, dia);
  if (ano < LIMITES.anoMinimo || data.getMonth() !== mes - 1 || data.getDate() !== dia || data > hoje) {
    return null;
  }
  return `${partes[3]}-${partes[2]}-${partes[1]}`;
}

export function formatarData(iso: string): string {
  return iso.split('-').reverse().join('/');
}

export function textoDeHoje(hoje: Date = new Date()): string {
  const dois = (n: number) => String(n).padStart(2, '0');
  return `${dois(hoje.getDate())}/${dois(hoje.getMonth() + 1)}/${hoje.getFullYear()}`;
}
