import type { CategoriaResposta, OficinaResposta } from '../api/tipos';
import { caminhoDaPagina } from '../dados/pagina';
import { cliente } from '../sessao/contexto';

const PAGINA = 100;

export async function carregarOficinas(): Promise<OficinaResposta[]> {
  const todas: OficinaResposta[] = [];
  for (;;) {
    const pagina = await cliente.pedir<OficinaResposta[]>('GET', caminhoDaPagina('/oficinas', todas.length, PAGINA));
    todas.push(...pagina);
    if (pagina.length < PAGINA) {
      return todas;
    }
  }
}

export function carregarCategorias(): Promise<CategoriaResposta[]> {
  return cliente.pedir<CategoriaResposta[]>('GET', '/categorias');
}

export function caminhoDosOrcamentos(idVeiculo: number): string {
  return `/veiculos/${idVeiculo}/orcamentos`;
}

export function caminhoDoOrcamento(idVeiculo: number, idOrcamento: number): string {
  return `${caminhoDosOrcamentos(idVeiculo)}/${idOrcamento}`;
}
