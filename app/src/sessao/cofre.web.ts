import type { Cofre } from './cofre';

let token: string | null = null;

export const cofre: Cofre = {
  ler: async () => token,
  guardar: async (novo) => {
    token = novo;
  },
  apagar: async () => {
    token = null;
  },
};
