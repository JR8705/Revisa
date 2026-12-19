export const TAMANHO_PAGINA = 20;

export type Pagina<T> = {
  itens: T[];
  fim: boolean;
};

export function juntarPagina<T extends { id: number }>(
  anterior: T[],
  nova: T[],
  deslocamento: number,
  limite: number,
): Pagina<T> {
  const vistos = new Set(deslocamento === 0 ? [] : anterior.map((item) => item.id));
  return {
    itens: deslocamento === 0 ? nova : [...anterior, ...nova.filter((item) => !vistos.has(item.id))],
    fim: nova.length < limite,
  };
}

export function caminhoDaPagina(caminho: string, deslocamento: number, limite: number): string {
  return `${caminho}?limite=${limite}&deslocamento=${deslocamento}`;
}

const ID_MAXIMO = 2147483647;

export function lerId(valor: string | string[] | undefined): number | null {
  if (typeof valor !== 'string' || !/^[1-9][0-9]{0,9}$/.test(valor)) {
    return null;
  }
  const id = Number(valor);
  return id <= ID_MAXIMO ? id : null;
}
